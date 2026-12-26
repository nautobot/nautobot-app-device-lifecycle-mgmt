# pylint: disable=logging-not-lazy, consider-using-f-string
"""Jobs for the CVE Tracking portion of the Device Lifecycle app."""

import json
import re
from collections.abc import Iterable
from datetime import date, datetime
from time import sleep

from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError
from nautobot.apps.config import get_app_settings_or_config
from nautobot.apps.exceptions import SecretError
from nautobot.apps.jobs import BooleanVar, Job, MultiObjectVar, ObjectVar, StringVar
from nautobot.dcim.models import Device, InventoryItem
from nautobot.dcim.models.devices import SoftwareVersion
from nautobot.extras.models import ExternalIntegration
from netutils.lib_mapper import NIST_LIB_MAPPER_REVERSE
from netutils.nist import get_nist_urls
from requests import Session
from requests.adapters import HTTPAdapter
from requests.exceptions import (
    HTTPError,
    InvalidHeader,
    InvalidProxyURL,
    InvalidSchema,
    InvalidURL,
    MissingSchema,
    RequestException,
    RetryError,
    TooManyRedirects,
    URLRequired,
)
from urllib3.util import Retry

from nautobot_device_lifecycle_mgmt.choices import CVESeverityChoices, CVSSScoreSourceChoices
from nautobot_device_lifecycle_mgmt.models import CVELCM, VulnerabilityLCM
from nautobot_device_lifecycle_mgmt.utils import standardize_cvss_severity

# Logged as the source of a CVSS score whose NIST entry does not name one.
UNNAMED_CVSS_SOURCE = "an unnamed source"

name = "CVE Tracking"  # pylint: disable=invalid-name

# Defaults for the NIST External Integration "retries" settings. NIST rate-limits its API strictly,
# so the default backoff leaves at least 2 seconds between retries.
DEFAULT_RETRY_MAX_ATTEMPTS = 3
DEFAULT_RETRY_BACKOFF = 2

# Statuses that mean NIST, or the CDN in front of it (520, 522 and 524), failed for the moment.
RETRY_STATUS_CODES = (502, 503, 504, 520, 522, 524)

# After this many Software Versions in a row fail, NIST is treated as down and the job stops searching.
MAX_CONSECUTIVE_FAILURES = 3

# RequestException subclasses that signal a malformed request or config error rather than a
# transient transport failure. Retrying these only burns backoff delays before failing the same way,
# so query_api fails fast on them instead of rebuilding the session.
NON_TRANSIENT_REQUEST_ERRORS = (
    MissingSchema,
    InvalidSchema,
    InvalidURL,
    InvalidHeader,
    InvalidProxyURL,
    URLRequired,
    TooManyRedirects,
)


def _is_nist_score(entry: dict) -> bool:
    """Return True if a CVSS metric entry of a NIST record is NIST's own score rather than another source's."""
    return entry.get("type") == "Primary"


class GenerateVulnerabilities(Job):
    """Generates VulnerabilityLCM objects based on CVEs that are related to Devices."""

    name = "Generate Vulnerabilities"
    description = "Generates any missing Vulnerability objects."
    read_only = False
    published_after = StringVar(
        regex=r"^[0-9]{4}\-[0-9]{2}\-[0-9]{2}$",
        label="CVEs Published After",
        description="Enter a date in ISO Format (YYYY-MM-DD) to only process CVEs published after that date.",
        default="1970-01-01",
        required=False,
    )
    debug = BooleanVar(description="Enable for more verbose logging.")

    class Meta:
        """Meta class for the job."""

        has_sensitive_variables = False
        field_order = [
            "published_after",
            "_task_queue",
            "debug",
        ]

    def run(self, published_after, debug=False):  # pylint: disable=too-many-locals, arguments-differ
        """Check if software assigned to each device is valid. If no software is assigned return warning message."""
        # Although the default is set on the class attribute for the UI, it doesn't default for the API
        published_after = published_after if published_after is not None else "1970-01-01"
        cves = CVELCM.objects.filter(published_date__gte=datetime.fromisoformat(published_after))
        count_before = VulnerabilityLCM.objects.count()

        for cve in cves:
            if debug:
                self.logger.info(
                    "Generating vulnerabilities for CVE %s" % cve,
                    extra={"object": cve},
                )
            for software in cve.affected_softwares.all():
                for device in Device.objects.filter(software_version=software):
                    VulnerabilityLCM.objects.get_or_create(cve=cve, software=software, device=device)

                for inventory_item in InventoryItem.objects.filter(software_version=software):
                    VulnerabilityLCM.objects.get_or_create(cve=cve, software=software, inventory_item=inventory_item)

        diff = VulnerabilityLCM.objects.count() - count_before
        self.logger.info("Processed %d CVEs and generated %d Vulnerabilities." % (cves.count(), diff))


class NistCveSyncSoftware(Job):
    """Checks all device SoftwareVersion for NIST recorded vulnerabilities."""

    name = "NIST - Software CVE Search"
    description = "Searches the NIST DBs for CVEs related to SoftwareVersion"
    read_only = False

    nist_integration = ObjectVar(
        model=ExternalIntegration,
        query_params={
            "name__contains": "NIST",
        },
        description="Select the NIST integration to use",
        required=True,
        default=lambda: ExternalIntegration.objects.get(name="NAUTOBOT DLM NIST EXTERNAL INTEGRATION"),
    )

    force_cve_updates = BooleanVar(
        default=False,
        label="Force CVE Updates",
        description="Forces update of all CVE objects from NIST records.",
    )

    software_versions = MultiObjectVar(
        model=SoftwareVersion,
        description="Select the Software Versions to search. Leave empty to search all Software Versions.",
        required=False,
    )

    class Meta:  # pylint: disable=too-few-public-methods
        """Meta class for the job."""

        commit_default = True
        soft_time_limit = 3600

    def __init__(self, *args, **kwargs):
        """Initialize the job for use with the NIST API Key."""
        super().__init__(*args, **kwargs)
        self.nist_api_key = None
        self.nist_session = None
        self.cvss_score_source = CVSSScoreSourceChoices.NIST

    def nist_session_init(self):
        """Initialize the NIST session."""
        retries = Retry(
            total=self.integration.extra_config.get("retries", {}).get("max_attempts", DEFAULT_RETRY_MAX_ATTEMPTS),
            backoff_factor=self.integration.extra_config.get("retries", {}).get("backoff", DEFAULT_RETRY_BACKOFF),
            status_forcelist=RETRY_STATUS_CODES,
            allowed_methods=["GET"],
        )
        session = Session()
        session.mount("https://", HTTPAdapter(max_retries=retries))
        session.headers.update({"apiKey": self.nist_api_key})
        return session

    def run(self, *args, **kwargs: dict):  # pylint: disable=too-many-locals,too-many-statements
        """Check all software in DLC against NIST database and associate registered CVEs.

        Args:
            *args: Variable length argument list.
            **kwargs: Arbitrary keyword arguments.
        """
        if kwargs.get("nist_integration"):
            self.integration = kwargs["nist_integration"]  # pylint: disable=attribute-defined-outside-init
        else:
            self.logger.error("NIST ExternalIntegration object is required.")
            return

        try:
            self.nist_api_key = (
                kwargs.get("nist_integration").secrets_group.secrets.get(name="NAUTOBOT DLM NIST API KEY").get_value()
            )  # pylint: disable=attribute-defined-outside-init
        except SecretError as err:
            self.logger.error(
                "This job REQUIRES a fully configured Secret named 'NAUTOBOT DLM NIST API KEY'.  Please refer to the documentation to obtain an api key and complete configuration. %s",
                err,
            )
            return

        self.cvss_score_source = get_app_settings_or_config("nautobot_device_lifecycle_mgmt", "CVSS_SCORE_SOURCE")
        force_cve_updates = kwargs.get("force_cve_updates", False)
        cve_counter = 0
        # CVEs created or updated during this run, so a forced update runs once per CVE.
        synced_cves = set()
        failed_versions = []
        consecutive_failures = 0
        unchecked_count = 0

        self.nist_session = self.nist_session_init()

        software_qs = self.get_software_versions(kwargs.get("software_versions"))
        # len() evaluates and caches the queryset so the loop below reuses those rows;
        # .count() would issue a separate COUNT(*) and leave the loop to re-query.
        software_count = len(software_qs)

        for position, software in enumerate(software_qs, start=1):
            platform = software.platform.network_driver.lower()
            version = software.version.replace(" ", "")

            if platform not in NIST_LIB_MAPPER_REVERSE:
                self.logger.warning(
                    "OS Platform %s is not yet supported; Skipping.",
                    platform,
                    extra={"object": software.platform, "grouping": "CVE Information"},
                )
                continue

            try:
                cpe_software_search_urls = get_nist_urls(platform, version)
            # Known possible errors from netutils.nist method when it cannot parse the version
            except (AttributeError, TypeError, ValueError) as err:
                self.logger.error(
                    "There was an error in creating URLs for this Software Version. Please check the version value for %s %s %s. ERROR: %s",
                    software.platform.name,
                    software.platform.network_driver,
                    software.version,
                    err,
                    extra={"grouping": "URL Creation"},
                )
                continue

            if not cpe_software_search_urls:
                self.logger.error(
                    "The URL generator was not able to create URLs for this Software Version. Please check the version value for %s %s %s.",
                    software.platform.name,
                    software.platform.network_driver,
                    software.version,
                    extra={"grouping": "URL Creation"},
                )
                continue
            # URLS are obtaind from netutils.nist method that includes the NIST URL.
            # We need to remove the NIST URL and replace it with the one from the integration in order to allow customization if needed.
            cpe_software_search_urls = [
                re.sub(r"^.*(?=\?)", self.integration.remote_url, cpe_url) for cpe_url in cpe_software_search_urls
            ]

            self.logger.info(
                "Gathering CVE Information for Software Version: %s",
                version,
                extra={"object": software.platform, "grouping": "CVE Information"},
            )

            try:
                software_cve_info = self.get_cve_info(cpe_software_search_urls, software)
            except NON_TRANSIENT_REQUEST_ERRORS:
                # A configuration error fails every Software Version the same way.
                raise
            except (RequestException, json.JSONDecodeError) as err:
                failed_versions.append(f"{software.platform.name} {software.version}")
                consecutive_failures += 1
                self.logger.error(
                    "Unable to get CVE information for Software Version %s. ERROR: %s",
                    software.version,
                    err,
                    extra={"object": software, "grouping": "CVE Information"},
                )
                if consecutive_failures == MAX_CONSECUTIVE_FAILURES:
                    unchecked_count = software_count - position
                    break
                sleep(self.integration.extra_config.get("api_call_delay", 6))
                continue
            consecutive_failures = 0
            all_software_cve_info = {**software_cve_info["new"], **software_cve_info["existing"]}

            cve_counter += len(software_cve_info["new"])
            self.create_dlc_cves(software_cve_info["new"], software)
            synced_cves.update(software_cve_info["new"])

            self.associate_and_update_cves(all_software_cve_info, software, force_cve_updates, synced_cves)

            # API Rest Timer
            sleep(self.integration.extra_config.get("api_call_delay", 6))

        self.nist_session.close()

        self.logger.info(
            "Performed discovery on %s software version(s). Created %s CVE.",
            software_count - len(failed_versions) - unchecked_count,
            cve_counter,
            extra={"grouping": "CVE Creation"},
        )

        if failed_versions:
            message = (
                f"NIST requests failed for {len(failed_versions)} software version(s): {', '.join(failed_versions)}."
            )
            if unchecked_count:
                message += (
                    f" Stopped after {MAX_CONSECUTIVE_FAILURES} failures in a row;"
                    f" {unchecked_count} more software version(s) were not checked."
                )
            self.fail(message)

    def associate_and_update_cves(
        self, cpe_cves: dict, software: SoftwareVersion, force_cve_updates: bool, synced_cves: set
    ) -> None:
        """Associate CVEs with a Software Version and update them from their NIST records.

        A CVE is updated when its NIST Modified Date differs from its Last Modified Date. With
        ``force_cve_updates``, a CVE is also updated if it has not been created or updated during
        this run yet.

        Args:
            cpe_cves (dict): CVE information from NIST for the Software Version, keyed by CVE name.
            software (SoftwareVersion): SoftwareVersion object to associate with the CVEs.
            force_cve_updates (bool): Update every CVE regardless of its Last Modified Date.
            synced_cves (set): Names of CVEs created or updated during this run. Updated CVEs are added to it.
        """
        for software_cve, cve_info in cpe_cves.items():
            try:
                matching_dlc_cve = CVELCM.objects.get(name=software_cve)
            except CVELCM.DoesNotExist:
                self.logger.warning(
                    "CVE %s does not exist in the DLM DB. Skipping.",
                    software_cve,
                    extra={"object": software, "grouping": "CVE Association"},
                )
                continue

            try:
                matching_dlc_cve.affected_softwares.add(software)
            except IntegrityError as err:
                self.logger.error(
                    "Unable to create association between CVE and Software Version.  ERROR: %s",
                    err,
                    extra={"object": matching_dlc_cve, "grouping": "CVE Association"},
                )

            nist_modified = str(cve_info["modified_date"][0:10]) != str(matching_dlc_cve.last_modified_date)
            if nist_modified or (force_cve_updates and software_cve not in synced_cves):
                self.update_cve(matching_dlc_cve, cve_info)
                synced_cves.add(software_cve)

    @staticmethod
    def get_software_versions(software_versions: Iterable[SoftwareVersion] | None = None) -> Iterable[SoftwareVersion]:
        """Return the Software Versions to search for CVEs.

        Args:
            software_versions (Iterable[SoftwareVersion] | None): The Software Versions selected in the job form.
                The job form passes a QuerySet.

        Returns:
            Iterable[SoftwareVersion]: The selected Software Versions, returned unchanged. If none are
            selected, a QuerySet of all Software Versions.
        """
        if software_versions:
            return software_versions
        return SoftwareVersion.objects.all()

    def create_dlc_cves(self, cpe_cves: dict, software: SoftwareVersion) -> None:
        """Create CVE entries in the DLC database.

        Args:
            cpe_cves (dict): Dictionary of CVEs to be created.
            software (SoftwareVersion): SoftwareVersion object to associate with the CVE.
        """
        created_count = 0

        for cve, info in cpe_cves.items():
            try:
                description = info["description"]
            except TypeError:
                description = "No Description Provided from NIST DB."

            dlc_cve, created = CVELCM.objects.get_or_create(
                name=cve,
                description=description,
                published_date=date.fromisoformat(info.get("published_date", "1900-01-01")[0:10]),
                last_modified_date=date.fromisoformat(info.get("modified_date", "1900-01-01")[0:10]),
                link=info["url"],
                cvss=info["cvss_base_score"],
                cvss_vector=info["cvss_vector"],
                severity=info["cvss_severity"],
                cvss_v2=info["cvssv2_score"],
                cvss_v3=info["cvssv3_score"],
                comments="ENTRY CREATED BY NAUTOBOT NIST JOB",
            )

            if created:
                created_count += 1
                self.log_cvss_score_details(dlc_cve, info, "CVE Creation")

        self.logger.info("Created %s new CVEs.", created_count, extra={"object": software, "grouping": "CVE Creation"})

    def get_cve_info(self, cpe_software_search_urls: list, software: SoftwareVersion) -> dict:
        """Search NIST for software and related CVEs.

        Args:
            cpe_software_search_urls (list): List of URLs to query for CVE information.
            software (object): Software object being queried.

        Returns:
            dict: Dictionary containing new and existing CVE information.
        """
        cve_list = []
        all_cve_info = {"new": {}, "existing": {}}

        for cpe_software_search_url in cpe_software_search_urls:
            result = self.query_api(cpe_software_search_url)
            if result["totalResults"] > 0:
                cve_list.extend([cve for cve in result["vulnerabilities"] if cve not in cve_list])
        if cve_list:
            self.logger.info(
                "Received %s results.",
                len(cve_list),
                extra={"object": software, "grouping": "CVE Creation"},
            )
            all_cve_info = self.process_cves(cve_list, software)

        return all_cve_info

    def process_cves(self, cve_list: list, software: SoftwareVersion) -> dict:
        """Return processed CVE info categorized as new or existing.

        Args:
            cve_list (list): List of CVEs returned from CPE search.
            software (object): Software object being queried.

        Returns:
            dict: Dictionary of CVEs categorized as new or existing.
        """
        processed_cve_info = {"new": {}, "existing": {}}
        dlc_cves = CVELCM.objects.values_list("name", flat=True)

        for cve in cve_list:
            if not cve["cve"]["id"].startswith("CVE"):
                continue
            if cve["cve"]["id"] not in dlc_cves:
                processed_cve_info["new"].update({cve["cve"]["id"]: self.prep_cve_for_dlc(cve["cve"])})
            else:
                processed_cve_info["existing"].update({cve["cve"]["id"]: self.prep_cve_for_dlc(cve["cve"])})
        self.logger.info(
            "Prepared %s CVE for creation." % len(processed_cve_info["new"]),
            extra={"object": software, "grouping": "CVE Creation"},
        )

        return processed_cve_info

    def query_api(self, url: str) -> dict:
        """Query the NIST API for the requested CVE.

        Retries on transient transport failures (remote stream/connection resets) by
        rebuilding the session, since urllib3 does not auto-retry once a response body
        has started streaming.

        Args:
            url (str): The API endpoint being queried.

        Returns:
            dict: Dictionary of returned results if successful.
        """
        retries_cfg = self.integration.extra_config.get("retries", {})
        max_attempts = max(1, retries_cfg.get("max_attempts", DEFAULT_RETRY_MAX_ATTEMPTS))
        backoff = retries_cfg.get("backoff", DEFAULT_RETRY_BACKOFF)

        last_err = None
        for attempt in range(1, max_attempts + 1):
            try:
                result = self.nist_session.get(url)
                result.raise_for_status()
                return result.json()
            except HTTPError as err:
                code = err.response.status_code
                self.logger.error(
                    "The NIST Service is currently unavailable. Status Code: %s. Try running the job again later.", code
                )
                raise
            except json.JSONDecodeError as err:
                self.logger.error("Invalid JSON response from NIST Service: %s", err)
                raise
            except RetryError as err:
                # The session layer already retried the RETRY_STATUS_CODES responses. Retrying here would repeat
                # that whole cycle against the rate-limited NIST API.
                self.logger.error(
                    "The NIST Service kept returning an error status after %s session retries. "
                    "Try running the job again later. ERROR: %s",
                    self.integration.extra_config.get("retries", {}).get("max_attempts", DEFAULT_RETRY_MAX_ATTEMPTS),
                    err,
                )
                raise
            except NON_TRANSIENT_REQUEST_ERRORS as err:
                self.logger.error(
                    "Malformed NIST request (%s); this is a configuration error and will not be retried. ERROR: %s",
                    type(err).__name__,
                    err,
                )
                raise
            except RequestException as err:
                last_err = err
                if attempt < max_attempts:
                    self.logger.warning(
                        "NIST request failure on attempt %s/%s; rebuilding session and retrying. ERROR: %s",
                        attempt,
                        max_attempts,
                        err,
                    )
                    self.nist_session.close()
                    self.nist_session = self.nist_session_init()
                    sleep(backoff * attempt)

        self.logger.error("NIST request failed after %s attempts. ERROR: %s", max_attempts, last_err)
        raise last_err

    @staticmethod
    def convert_v2_base_score_to_severity(score: float) -> str:
        """Use V2 Base Score to convert to a ``CVESeverityChoices`` value.

        Args:
            score (float): CVSS V2 Base Score.

        Returns:
            str: A ``CVESeverityChoices`` value. Out-of-band scores return
            ``CVESeverityChoices.NONE``.
        """
        if 0.0 <= score <= 3.9:
            return CVESeverityChoices.LOW
        if 4.0 <= score <= 6.9:
            return CVESeverityChoices.MEDIUM
        if 7.0 <= score <= 10.0:
            return CVESeverityChoices.HIGH
        return CVESeverityChoices.NONE

    @staticmethod
    def get_preferred_cvss_metric(metric_entries: list) -> dict:
        """Return NIST's own entry from a list of CVSS metric entries for one CVSS version.

        A NIST CVE record can hold several entries per CVSS version: NIST's own assessment
        (``type`` of ``Primary``) and scores from other sources such as the vendor (``Secondary``).

        Args:
            metric_entries (list): The entries of one ``cvssMetricV*`` key from a NIST CVE record.

        Returns:
            dict: The ``Primary`` entry, or the first entry if there is no ``Primary`` entry.
        """
        return next((entry for entry in metric_entries if entry.get("type") == "Primary"), metric_entries[0])

    @staticmethod
    def get_highest_cvss_score(cve_metrics: dict | None, score_source: str) -> dict:
        """Return the CVSS Base Score, Severity, Vector and source of the score to use for a CVE.

        NIST's own scores are ``Primary`` entries. ``score_source`` picks the score:

        - ``nist``: NIST's score for the highest version NIST scored, else the highest version's first score.
        - ``vendor``: the first non-NIST score for the highest version another source scored, else as ``nist``.
        - ``highest_version``: the highest score of the highest version, NIST's on a tie.

        CVSS v2 severity is always derived from the base score. All other versions
        use the ``baseSeverity`` of the chosen entry. If the entry has no ``baseScore``,
        the score is ``None`` and a v2 severity is ``CVESeverityChoices.NONE``.

        Args:
            cve_metrics (dict | None): The ``metrics`` object from a NIST CVE record.
            score_source (str): A ``CVSSScoreSourceChoices`` value.

        Returns:
            dict: The ``cvss_base_score``, ``cvss_severity``, ``cvss_vector`` and ``cvss_source``.
            ``cvss_source`` names the score's source when the configured source had no score
            (``UNNAMED_CVSS_SOURCE`` if the entry names none), otherwise ``None``. If no CVSS metrics are
            available, the score is ``None``, the severity is ``CVESeverityChoices.NONE`` and the vector is empty.
        """
        # The record's CVSS version keys (cvssMetricV2, cvssMetricV30, cvssMetricV31, cvssMetricV40) sort by version
        # as strings, so max() returns the highest version.
        versions = [key for key, entries in (cve_metrics or {}).items() if key.startswith("cvssMetricV") and entries]
        if versions:
            versions_scored_by_nist = [
                version for version in versions if any(_is_nist_score(entry) for entry in cve_metrics[version])
            ]
            versions_scored_by_others = [
                version for version in versions if any(not _is_nist_score(entry) for entry in cve_metrics[version])
            ]
            # True when the configured source has no score and another source's score is used instead.
            used_fallback = False

            # The highest score of the highest version. NIST's score wins a tie, and an entry without a score loses.
            if score_source == CVSSScoreSourceChoices.HIGHEST_VERSION:
                chosen_version = max(versions)
                chosen_entry = max(
                    cve_metrics[chosen_version],
                    key=lambda entry: (entry["cvssData"].get("baseScore", -1), _is_nist_score(entry)),
                )
            # The first non-NIST score of the highest version that another source scored.
            elif score_source == CVSSScoreSourceChoices.VENDOR and versions_scored_by_others:
                chosen_version = max(versions_scored_by_others)
                chosen_entry = next(entry for entry in cve_metrics[chosen_version] if not _is_nist_score(entry))
            # NIST's score for the highest version NIST scored. Also `vendor`'s fallback when only NIST scored.
            elif versions_scored_by_nist:
                chosen_version = max(versions_scored_by_nist)
                chosen_entry = next(entry for entry in cve_metrics[chosen_version] if _is_nist_score(entry))
                used_fallback = score_source == CVSSScoreSourceChoices.VENDOR
            # NIST has not scored the CVE: the first score of the highest version.
            else:
                chosen_version = max(versions)
                chosen_entry = cve_metrics[chosen_version][0]
                used_fallback = True

            cvss_data = chosen_entry["cvssData"]
            base_score = cvss_data.get("baseScore")
            if chosen_version == "cvssMetricV2":
                severity = (
                    NistCveSyncSoftware.convert_v2_base_score_to_severity(base_score)
                    if base_score is not None
                    else CVESeverityChoices.NONE
                )
            else:
                severity = standardize_cvss_severity(cvss_data.get("baseSeverity"))
            return {
                "cvss_base_score": base_score,
                "cvss_severity": severity,
                "cvss_vector": cvss_data.get("vectorString", ""),
                "cvss_source": (chosen_entry.get("source") or UNNAMED_CVSS_SOURCE) if used_fallback else None,
            }

        return {
            "cvss_base_score": None,
            "cvss_severity": CVESeverityChoices.NONE,
            "cvss_vector": "",
            "cvss_source": None,
        }

    @staticmethod
    def get_legacy_cvss_scores(cve_metrics: dict | None) -> dict:
        """Return the values for the deprecated ``cvss_v2`` and ``cvss_v3`` fields.

        These fields hold the ``exploitabilityScore`` of the v2 and v3.x (v3.1 preferred over v3.0)
        metrics, preferring NIST's own entry for each version. If NIST does not provide an
        exploitability score for a version, including when the CVE has no metric for that version,
        the field is ``None``.

        Args:
            cve_metrics (dict | None): The ``metrics`` object from a NIST CVE record.

        Returns:
            dict: The ``cvssv2_score`` and ``cvssv3_score``.
        """
        cve_metrics = cve_metrics or {}
        v2_metric = cve_metrics.get("cvssMetricV2")
        v3_metric = cve_metrics.get("cvssMetricV31") or cve_metrics.get("cvssMetricV30")
        return {
            "cvssv2_score": (
                NistCveSyncSoftware.get_preferred_cvss_metric(v2_metric).get("exploitabilityScore")
                if v2_metric
                else None
            ),
            "cvssv3_score": (
                NistCveSyncSoftware.get_preferred_cvss_metric(v3_metric).get("exploitabilityScore")
                if v3_metric
                else None
            ),
        }

    def prep_cve_for_dlc(self, cve_json: dict) -> dict:
        """Convert CVE info into a format compatible with the DLC model.

        Args:
            cve_json (dict): JSON object containing CVE information.

        Returns:
            dict: Dictionary of CVE information formatted for DLC.
        """
        cve_name = cve_json["id"]
        cve_description = next(
            (desc["value"] for desc in cve_json["descriptions"] if desc["lang"] == "en"),
            "No English description provided.",
        )

        cve_published_date = cve_json["published"]
        cve_modified_date = cve_json["lastModified"]

        # Determine URL
        if len(cve_json["references"]) > 0:
            cve_url = cve_json["references"][0].get("url", f"https://www.cvedetails.com/cve/{cve_name}/")
        else:
            cve_url = f"https://www.cvedetails.com/cve/{cve_name}/"

        cve_metrics = cve_json.get("metrics") or {}
        cvss_details = self.get_highest_cvss_score(cve_metrics, self.cvss_score_source)
        has_cvss_metric = any(key.startswith("cvssMetricV") and value for key, value in cve_metrics.items())

        return {
            "url": cve_url,
            "description": cve_description,
            "published_date": cve_published_date,
            "modified_date": cve_modified_date,
            **cvss_details,
            "cvss_base_score_missing": has_cvss_metric and cvss_details["cvss_base_score"] is None,
            **self.get_legacy_cvss_scores(cve_metrics),
        }

    def log_cvss_score_details(self, dlc_cve: CVELCM, cve_info: dict, grouping: str) -> None:
        """Log where a created or updated CVE's CVSS score came from, and warn if it has no base score.

        An info message names the score's source when the configured ``CVSS_SCORE_SOURCE`` had no score
        for the CVE. A warning is logged when NVD provided a CVSS metric without a base score.

        Args:
            dlc_cve (CVELCM): The CVE that was created or updated.
            cve_info (dict): The CVE information from ``prep_cve_for_dlc`` used to create or update the CVE.
            grouping (str): The job log grouping to log under.
        """
        cvss_source = cve_info.get("cvss_source")
        if cvss_source is not None:
            self.logger.info(
                "CVSS score provided by %s for %s",
                cvss_source,
                dlc_cve.name,
                extra={"object": dlc_cve, "grouping": grouping},
            )
        if cve_info.get("cvss_base_score_missing"):
            self.logger.warning(
                "NVD did not provide a CVSS base score for %s; the CVSS Base Score is empty.",
                dlc_cve.name,
                extra={"object": dlc_cve, "grouping": grouping},
            )

    def update_cve(self, current_dlc_cve: CVELCM, updated_cve: dict) -> None:
        """Overwrite a CVE with the latest NIST information.

        Args:
            current_dlc_cve (CVELCM): Current CVE object from the DLM database.
            updated_cve (dict): Latest CVE information from the software pull.
        """
        update_message = "LAST AUTOMATED UPDATE BY NAUTOBOT NIST JOB"
        description = updated_cve.get("description", "No description provided from NIST DB")
        current_dlc_cve.description = description

        timestamp = datetime.now().strftime("%Y-%b-%d %H:%M:%S")
        current_dlc_cve.last_modified_date = f"{updated_cve['modified_date'][0:10]}"
        current_dlc_cve.link = updated_cve["url"]
        current_dlc_cve.cvss = updated_cve["cvss_base_score"]
        current_dlc_cve.cvss_vector = updated_cve["cvss_vector"]
        current_dlc_cve.severity = updated_cve["cvss_severity"]
        current_dlc_cve.cvss_v2 = updated_cve["cvssv2_score"]
        current_dlc_cve.cvss_v3 = updated_cve["cvssv3_score"]

        if update_message not in current_dlc_cve.comments:
            current_dlc_cve.comments = f"{update_message} - {timestamp}\nPlace any other comments below this line.\n\n{current_dlc_cve.comments}"
        else:
            lines = current_dlc_cve.comments.split("\n")
            lines[0] = f"{update_message} - {timestamp}\n"
            current_dlc_cve.comments = "\n".join(lines)

        try:
            current_dlc_cve.validated_save()
            self.logger.info("Modified CVE.", extra={"object": current_dlc_cve, "grouping": "CVE Updates"})
            self.log_cvss_score_details(current_dlc_cve, updated_cve, "CVE Updates")
        except ValidationError as err:
            self.logger.error(
                "Unable to update CVE. ERROR: %s", err, extra={"object": current_dlc_cve, "grouping": "CVE Updates"}
            )
