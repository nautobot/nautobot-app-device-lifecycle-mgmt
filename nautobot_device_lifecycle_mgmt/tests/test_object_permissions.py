"""Tests that app views and page extensions honor object-level permission constraints."""

import datetime
from unittest import mock

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from nautobot.apps.testing import TestCase
from nautobot.dcim.models import DeviceType

from nautobot_device_lifecycle_mgmt.choices import ReportRunTypeChoices
from nautobot_device_lifecycle_mgmt.models import (
    ContractLCM,
    DeviceHardwareNoticeResult,
    DeviceSoftwareValidationResult,
    HardwareLCM,
    InventoryItemSoftwareValidationResult,
    ValidatedSoftwareLCM,
)
from nautobot_device_lifecycle_mgmt.views import ReportOverviewHelper

from .conftest import create_inventory_items, create_softwares


@override_settings(EXEMPT_VIEW_PERMISSIONS=[])
class ReportObjectPermissionTest(TestCase):
    """The executive reports only summarize results the user is permitted to view."""

    @classmethod
    def setUpTestData(cls):
        inventory_items = create_inventory_items()
        devices = [item.device for item in inventory_items]
        now = timezone.now()
        cls.permitted_last_run = now - datetime.timedelta(days=2)
        restricted_last_run = now - datetime.timedelta(days=1)

        cls.hardware_notice = HardwareLCM(device_type=devices[0].device_type, end_of_support=datetime.date(2020, 1, 1))
        cls.hardware_notice.validated_save()

        # Each pair is created permitted first, so the restricted result is the most recently updated.
        cls.results = {}
        for model, kwargs_list in (
            (
                DeviceSoftwareValidationResult,
                [{"device": devices[0], "is_validated": True}, {"device": devices[1], "is_validated": False}],
            ),
            (
                InventoryItemSoftwareValidationResult,
                [
                    {"inventory_item": inventory_items[0], "is_validated": True},
                    {"inventory_item": inventory_items[1], "is_validated": False},
                ],
            ),
            (
                DeviceHardwareNoticeResult,
                [
                    {"device": devices[0], "hardware_notice": cls.hardware_notice, "is_supported": False},
                    {"device": devices[1], "hardware_notice": cls.hardware_notice, "is_supported": False},
                ],
            ),
        ):
            permitted, restricted = (
                model(run_type=ReportRunTypeChoices.REPORT_FULL_RUN, last_run=last_run, **kwargs)
                for kwargs, last_run in zip(kwargs_list, (cls.permitted_last_run, restricted_last_run))
            )
            permitted.validated_save()
            restricted.validated_save()
            cls.results[model] = permitted

        cls.reports = (
            ("validatedsoftware_device_report_list", "device_aggr", "plot_barchart_visual"),
            ("validatedsoftware_inventoryitem_report_list", "inventory_aggr", "plot_barchart_visual"),
            ("hardwarenotice_device_report_list", "device_aggr", "plot_barchart_visual_hardware_notice"),
        )

    def setUp(self):
        super().setUp()
        for model, permitted in self.results.items():
            self.add_permissions(
                f"{model._meta.app_label}.view_{model._meta.model_name}", constraints={"id": str(permitted.id)}
            )

    def _get_report(self, url_name):
        return self.client.get(reverse(f"plugins:nautobot_device_lifecycle_mgmt:{url_name}"))

    def test_summary_totals_exclude_restricted_results(self):
        for url_name, aggr_key, _ in self.reports:
            with self.subTest(report=url_name):
                response = self._get_report(url_name)
                self.assertHttpStatus(response, 200)
                self.assertEqual(response.context[aggr_key]["total"], 1)

    def test_last_run_excludes_restricted_results(self):
        for url_name, _, _ in self.reports:
            with self.subTest(report=url_name):
                response = self._get_report(url_name)
                self.assertEqual(response.context["report_last_run"], self.permitted_last_run)

    def test_bar_charts_exclude_restricted_results(self):
        for url_name, _, plot_method in self.reports:
            with self.subTest(report=url_name):
                with mock.patch.object(
                    ReportOverviewHelper, plot_method, wraps=getattr(ReportOverviewHelper, plot_method)
                ) as plot:
                    self._get_report(url_name)
                chart_qs = plot.call_args.args[0]
                self.assertEqual(sum(row["total"] for row in chart_qs), 1)

    def test_hardware_chart_excludes_restricted_hardware_notices(self):
        with mock.patch.object(
            ReportOverviewHelper,
            "plot_barchart_visual_hardware_notice",
            wraps=ReportOverviewHelper.plot_barchart_visual_hardware_notice,
        ) as plot:
            self._get_report("hardwarenotice_device_report_list")
        self.assertNotIn(self.hardware_notice, plot.call_args.kwargs["hardware_notices"])


@override_settings(EXEMPT_VIEW_PERMISSIONS=[])
class PageExtensionPermissionTestCase(TestCase):
    """Base class for the panels this app adds to core Device, Device Type, and Inventory Item pages."""

    @classmethod
    def setUpTestData(cls):
        cls.inventory_item = create_inventory_items()[0]
        cls.device = cls.inventory_item.device
        cls.device_type = cls.device.device_type

    def setUp(self):
        super().setUp()
        self.add_permissions("dcim.view_device", "dcim.view_devicetype", "dcim.view_inventoryitem")

    def assertPageShowsOnly(self, obj, visible=(), hidden=()):  # pylint: disable=invalid-name
        """Assert that the detail page of `obj` contains every `visible` marker and no `hidden` marker."""
        response = self.client.get(obj.get_absolute_url())
        self.assertHttpStatus(response, 200)
        for marker in visible:
            self.assertContains(response, marker)
        for marker in hidden:
            self.assertNotContains(response, marker)


class HardwareNoticeExtensionPermissionTest(PageExtensionPermissionTestCase):
    """Hardware notices on core pages are limited to notices the user is permitted to view."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.other_device_type, _ = DeviceType.objects.get_or_create(
            manufacturer=cls.device_type.manufacturer, model="Restricted Notice Type"
        )
        cls.visible_notice = HardwareLCM(
            device_type=cls.device_type, end_of_support=datetime.date(2030, 1, 1), comments="VISIBLE-NOTICE-A"
        )
        cls.visible_notice.validated_save()
        HardwareLCM(
            inventory_item=cls.inventory_item.part_id,
            end_of_support=datetime.date(2027, 1, 1),
            comments="SECRET-NOTICE-B",
        ).validated_save()
        HardwareLCM(
            device_type=cls.other_device_type, end_of_support=datetime.date(2025, 6, 30), comments="SECRET-NOTICE-C"
        ).validated_save()

    def setUp(self):
        super().setUp()
        self.add_permissions(
            "nautobot_device_lifecycle_mgmt.view_hardwarelcm", constraints={"id": str(self.visible_notice.id)}
        )

    def test_pages_exclude_restricted_hardware_notices(self):
        for obj, visible, hidden in (
            (self.device, ["VISIBLE-NOTICE-A"], ["SECRET-NOTICE-B"]),
            (self.device_type, ["VISIBLE-NOTICE-A"], []),
            (self.other_device_type, [], ["SECRET-NOTICE-C"]),
            (self.inventory_item, [], ["SECRET-NOTICE-B"]),
        ):
            with self.subTest(page=obj._meta.model_name, obj=str(obj)):
                self.assertPageShowsOnly(obj, visible=visible, hidden=hidden)


class ValidatedSoftwareExtensionPermissionTest(PageExtensionPermissionTestCase):
    """Validated software on core pages is limited to policies the user is permitted to view."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        visible_software, hidden_software = create_softwares()[:2]
        cls.visible_policy, cls.hidden_policy = (
            ValidatedSoftwareLCM(software=software, start=datetime.date(2024, 1, 1))
            for software in (visible_software, hidden_software)
        )
        for policy in (cls.visible_policy, cls.hidden_policy):
            policy.validated_save()
            policy.device_types.set([cls.device_type])
            policy.inventory_items.set([cls.inventory_item])

        # Only the hidden policy approves the software these objects run.
        for obj in (cls.device, cls.inventory_item):
            obj.software_version = hidden_software
            obj.validated_save()

    def setUp(self):
        super().setUp()
        self.add_permissions("dcim.view_softwareversion")
        self.add_permissions(
            "nautobot_device_lifecycle_mgmt.view_validatedsoftwarelcm", constraints={"id": str(self.visible_policy.id)}
        )

    def test_pages_exclude_restricted_validated_software(self):
        for obj in (self.device_type, self.device, self.inventory_item):
            with self.subTest(page=obj._meta.model_name):
                self.assertPageShowsOnly(
                    obj,
                    visible=[self.visible_policy.get_absolute_url()],
                    hidden=[self.hidden_policy.get_absolute_url()],
                )

    def test_software_badge_ignores_restricted_validated_software(self):
        for obj in (self.device, self.inventory_item):
            with self.subTest(page=obj._meta.model_name):
                self.assertPageShowsOnly(obj, visible=['">Invalid</span>'], hidden=['">Valid</span>'])

    def test_get_for_object_keeps_restriction_applied_first(self):
        for obj in (self.device_type, self.device, self.inventory_item):
            with self.subTest(obj=obj._meta.model_name):
                self.assertQuerySetEqual(
                    ValidatedSoftwareLCM.objects.restrict(self.user, "view").get_for_object(obj),
                    [self.visible_policy],
                )


class ContractExtensionPermissionTest(PageExtensionPermissionTestCase):
    """Contracts on Device pages are limited to contracts the user is permitted to view."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.visible_contract, hidden_contract = (
            ContractLCM(name=name, start=datetime.date(2024, 1, 1), end=datetime.date(2030, 1, 1))
            for name in ("VISIBLE-CONTRACT-A", "SECRET-CONTRACT-B")
        )
        for contract in (cls.visible_contract, hidden_contract):
            contract.validated_save()
            contract.devices.set([cls.device])

    def setUp(self):
        super().setUp()
        self.add_permissions(
            "nautobot_device_lifecycle_mgmt.view_contractlcm", constraints={"id": str(self.visible_contract.id)}
        )

    def test_device_page_excludes_restricted_contracts(self):
        self.assertPageShowsOnly(self.device, visible=["VISIBLE-CONTRACT-A"], hidden=["SECRET-CONTRACT-B"])


class SoftwareValidationBadgePermissionTest(PageExtensionPermissionTestCase):
    """The Valid/Invalid software badge is only shown to users permitted to view validated software."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.software = create_softwares()[0]
        policy = ValidatedSoftwareLCM(software=cls.software, start=datetime.date(2024, 1, 1))
        policy.validated_save()
        policy.device_types.set([cls.device_type])
        policy.inventory_items.set([cls.inventory_item])
        for obj in (cls.device, cls.inventory_item):
            obj.software_version = cls.software
            obj.validated_save()

    def setUp(self):
        super().setUp()
        self.add_permissions("dcim.view_softwareversion")

    def test_badge_hidden_without_validated_software_permission(self):
        for obj in (self.device, self.inventory_item):
            with self.subTest(page=obj._meta.model_name):
                self.assertPageShowsOnly(
                    obj,
                    visible=[self.software.get_absolute_url()],
                    hidden=['">Valid</span>', '">Invalid</span>'],
                )

    def test_badge_shown_with_validated_software_permission(self):
        self.add_permissions("nautobot_device_lifecycle_mgmt.view_validatedsoftwarelcm")
        for obj in (self.device, self.inventory_item):
            with self.subTest(page=obj._meta.model_name):
                self.assertPageShowsOnly(obj, visible=['">Valid</span>'])
