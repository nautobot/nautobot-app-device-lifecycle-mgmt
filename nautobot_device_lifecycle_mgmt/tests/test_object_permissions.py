"""Tests that app views and page extensions honor object-level permission constraints."""

import datetime
from unittest import mock

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from nautobot.apps.testing import TestCase

from nautobot_device_lifecycle_mgmt.choices import ReportRunTypeChoices
from nautobot_device_lifecycle_mgmt.models import (
    DeviceHardwareNoticeResult,
    DeviceSoftwareValidationResult,
    HardwareLCM,
    InventoryItemSoftwareValidationResult,
)
from nautobot_device_lifecycle_mgmt.views import ReportOverviewHelper

from .conftest import create_inventory_items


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
