# v4.3 Release Notes

This document describes all new features and changes in the release. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Release Overview

- Added CVSS v4.0 support to the NIST CVE Search Job. The Job now sets a CVE's CVSS Base Score and Severity from NIST's own score for the highest CVSS version that NIST has scored, and stores that score's vector in the new CVSS Vector field. Existing CVEs keep their previous values until the Job is run with the new Force CVE Updates option, as described in [Migrating to DLM App Version 4.3.0](../upgrade.md#migrating-to-dlm-app-version-430).
- Added the `CVSS_SCORE_SOURCE` setting (default `nist`) to choose whether the NIST CVE Search Job uses NIST's score, the vendor's score or the highest score.
- Changed `save()` on Hardware Notice, Validated Software, Contract and Vendor objects to no longer run model validation. Use `validated_save()` to save with validation.
- Dropped support for Python 3.10. This release requires Python 3.11 or later and Nautobot 3.1.0 or later.
- Deprecated the `cvss_v2` and `cvss_v3` fields on the CVE model. They will be removed in version 5.0.
- Added options to limit the NIST CVE Search Job to selected Software Versions, and the Device Software Validation Report job to selected Platforms and Tenants.
- Added an Expiring Soon badge and filter to Hardware Notices, controlled by the new `expiring_soon_days` setting (default `180`).
- Added a Devices tab to the contract page, and contract details and an Add Contract button to the device page.
- Fixed the count links on the report pages ignoring the report filters, and the Device Type and Part ID summary tables not loading on Nautobot 3.1 and later.

## [v4.3.0 (2026-12-01)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v4.3.0)

### Security

- [GHSA-f7jh-7qgr-2rq9](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-f7jh-7qgr-2rq9) - Fixed the software validation and hardware notice report summaries, charts, and last run dates including results outside the user's object-level permission constraints.
- [GHSA-j2wg-v268-vcrg](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-j2wg-v268-vcrg) - Fixed the software validation badge on Device and Inventory Item pages being shown to users without permission to view validated software.
- [GHSA-m2q9-6pwf-w529](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-m2q9-6pwf-w529) - Fixed hardware notices on Device, Device Type, and Inventory Item pages ignoring object-level permission constraints.
- [GHSA-7qfg-92xp-h466](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-7qfg-92xp-h466) - Fixed validated software on Device, Device Type, and Inventory Item pages, including the software validation badge, ignoring object-level permission constraints.
- [GHSA-q5gv-ggx2-83h6](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-q5gv-ggx2-83h6) - Fixed contracts on Device pages ignoring object-level permission constraints.

### Added

- [#211](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/211) - Added a Devices tab to the contract page listing the devices and inventory items under the contract, and a Contracts filter to the Inventory Item list.
- [#268](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/268) - Added an optional Location column to the Device Software Validation results list.
- [#339](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/339) - Added an Add Contract button to the Contracts panel on the device page, which opens the contract form with the device already selected.
- [#341](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/341) - Added the option to limit the Device Software Validation Report job to selected tenants.
- [#378](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/378) - Added a Device filter to Hardware Notices that returns the notices for a device's type and its inventory items.
- [#379](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/379) - Added an Expiring Soon badge and filter for Hardware Notices whose End of Support falls within the new `expiring_soon_days` setting (180 days by default).
- [#393](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/393) - Added the option to limit the Device Software Validation Report job to selected platforms.
- [#417](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/417) - Added the Vendor, Contract Type, Support Level and Number columns to the Contracts panel on the device page, and an optional Number column to the Contracts list.
- [#432](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/432) - Added a Platform filter to the Validated Software list.
- [#598](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/598) - Added optional Devices, Device Types, Device Roles, Inventory Items and Object Tags columns to the Validated Software list.
- [#604](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/604) - Added an optional `Software Versions` filter to the `NIST - Software CVE Search` job so the search can be scoped to selected Software Versions instead of always searching all of them.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Added a CVSS Vector field to the CVE model. It holds the vector string of the score used for the CVSS Base Score.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Added the `cvss_vector` field to the CVE REST API and the CVE filters.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Added a CVSS Vector column to the CVE list view that can be enabled with the table's Configure option.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Added a pop-up to the CVE detail page that explains each metric in the CVSS vector string and links to the official CVSS calculator.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Added a Force CVE Updates option to the NIST CVE Search Job that updates every CVE from its NIST record, even if the CVE's Last Modified Date has not changed, so that existing CVEs can be filled in after upgrading.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Added validation to the CVSS Vector field on the CVE form that rejects unsupported CVSS versions and malformed or unknown metrics.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Added an info log message to the NIST CVE Search Job that names the source of the CVSS Base Score when the Job creates or updates a CVE using a score from a source other than NIST.
- [#671](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/671) - Added a `CVSS_SCORE_SOURCE` setting that selects whose CVSS score the NIST CVE Search Job uses.

### Changed

- [#453](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/453) - Changed the software validation and hardware notice reports to show zero counts without a link.
- [#457](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/457) - Changed `save()` on Hardware Notice, Validated Software, Contract and Vendor objects to no longer run model validation, which `validated_save()` already does. Use `validated_save()` to save with validation.
- [#598](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/598) - Changed the Tenant column on the Validated Software list to link each tenant.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Changed the NIST CVE Search Job to set a CVE's CVSS Base Score and Severity from NIST's own score for the highest CVSS version that NIST has scored, including CVSS v4.0. If NIST has not scored the CVE, the first score of the highest available version is used, which is usually the vendor's.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Changed the NIST CVE Search Job to leave the `cvss_v2` and `cvss_v3` fields empty when NIST does not provide an exploitability score, instead of setting them to 10 or 0.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Changed the NIST CVE Search Job to leave the CVSS Base Score empty when NIST provides a CVSS metric without a base score, and to log a warning when it creates or updates such a CVE.
- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Changed the default CVE list view columns to leave out the deprecated CVSSv2 Score and CVSSv3 Score columns, which can still be enabled with the table's Configure option.
- [#651](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/651) - Changed the CVE, Software, Device and Inventory Item fields on the Vulnerability form to search as you type instead of loading every object.

### Deprecated

- [#630](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/630) - Deprecated the `cvss_v2` and `cvss_v3` fields on the CVE model, which will be removed in version 5.0. Migrate this data to a custom field.

### Fixed

- [#231](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/231) - Fixed report links and CSV exports returning no results for device type models or part IDs containing characters such as `+`.
- [#231](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/231) - Fixed the valid count link on the Inventory Item Software Validation report returning no results.
- [#354](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/354) - Removed the Tags field from the Vendor form, as Vendors do not support tags and the selection was discarded on save.
- [#453](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/453) - Fixed the count links on the software validation and hardware notice reports ignoring the report filters, and the Invalid summary link also listing items without software.
- [#453](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/453) - Fixed the Device Type Summary and Inventory Item Part ID Summary tables on the report pages never loading their rows on Nautobot 3.1 and later.
- [#502](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/502) - Fixed the Status field missing from the Vulnerability bulk edit form.
- [#565](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/565) - Fixed the `tag` filter form field on the CVE and Vulnerability list views. It was named `tag` while the corresponding filterset filter is `tags`, so the field could never bind and filtering by tag was rejected with "Invalid filters were specified".
- [#565](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/565) - Fixed the missing `exclude_status` filter on `VulnerabilityLCMFilterSet`. The filter form offered the field but the filterset had no matching filter.
- [#565](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/565) - Fixed a server error when sorting the Vulnerability list view by the Name column. `VulnerabilityLCM` has no `name` field - the label comes from `__str__` - so the column is no longer orderable.
- [#565](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/565) - Fixed the Devices, Inventory Items and Object Tags filters on the Validated Software list view, which rejected the value selected in the UI with "Select a valid choice. <uuid> is not one of the available choices". The filters on `ValidatedSoftwareLCMFilterSet` matched on the natural key only, while the filter form submitted a primary key. All six related-object filters there are now `NaturalKeyOrPKMultipleChoiceFilter` and accept either a primary key or a natural key. Filters whose target has a non-unique natural key (`devices`, `inventory_items`, `device_types`) use `prefers_id=True`, so the UI submits primary keys while the natural key still works as a query parameter.
- [#565](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/565) - Fixed the Status filter on the Contract list view. `ContractLCMFilterSet` was missing `StatusModelFilterSetMixin`, so the auto-generated filter matched on primary key while the filter form submitted the status name.
- [#605](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/605) - Fixed the `NIST - Software CVE Search` job to retry any transient `requests` failure instead of only a fixed list of transport errors. HTTP errors, invalid JSON responses, and malformed request or configuration errors (such as `MissingSchema`, `InvalidURL`, and `TooManyRedirects`) are not retried.
- [#605](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/605) - Fixed the `NIST - Software CVE Search` job to stop retrying 502/503/504 responses at the job layer after the session layer has used up its retries for them.
- [#605](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/605) - Fixed the `NIST - Software CVE Search` job to make at least one request when the `max_attempts` retry setting is below 1.
- [#605](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/605) - Fixed the default `backoff` retry setting of the `NIST - Software CVE Search` job to be 2, matching the documentation and the default External Integration.
- [#623](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/623) - Fixed the NIST API key being linked to its secrets group with invalid access type and secret type values, including on existing installations.
- [#625](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/625) - Fixed the NIST - Software CVE Search job crashing on Software Versions with an unparsable version or a platform that has no manufacturer or no NIST mapping.
- [#626](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/626) - Fixed the NIST CVE Search Job failing on CVEs that have no CVSS v3.x or v2 score.
- [#651](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/651) - Fixed the capitalization of the CVE field label on the Vulnerability form.
- [#673](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/673) - Fixed the software validation and hardware notice report pages failing to load when there are no results to chart.

### Dependencies

- [#668](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/668) - Dropped support for Python 3.10.

### Documentation

- Updated the compatibility matrix with the 4.1.X and 4.2.X releases, and recorded that 4.2.1 raises the minimum supported Nautobot version to 3.1.0.
- Updated the v4.3.0 upgrade steps with the CVSS score source and Software Versions options, and changed the planned removal of the deprecated DLM models and CVE fields to version 5.0.

### Housekeeping

- [#636](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/636) - Added tests that catch regressions in the Contract `status` and Vulnerability `exclude_status` filters.
- [#653](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/653) - Updated CODEOWNERS.
- [#654](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/654) - Moved the test data generator to the `generate_nautobot_device_lifecycle_mgmt_test_data` command, so that `invoke generate-test-data` runs it.
- [#654](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/654) - Fixed the test data generator creating objects that fail model validation.

