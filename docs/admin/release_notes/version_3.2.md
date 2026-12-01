# v3.2 Release Notes

This document describes all new features and changes in the release. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Release Overview

Device Lifecycle Management App version 3.2.0 adds support for ArubaOS and PanOS in NIST CVE discovery and several UI and backend improvements.

!!! warning
    This release increases the minimum supported Nautobot version to 2.4.20.

!!! warning
    This release drops support for Python 3.9. Python 3.10 is now the minimum required version.

<!-- towncrier release notes start -->


## [v3.2.6 (2026-12-01)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v3.2.6)

### Security

- [GHSA-f7jh-7qgr-2rq9](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-f7jh-7qgr-2rq9) - Fixed the software validation and hardware notice report summaries, charts, and last run dates including results outside the user's object-level permission constraints.
- [GHSA-j2wg-v268-vcrg](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-j2wg-v268-vcrg) - Fixed the software validation badge on Device and Inventory Item pages being shown to users without permission to view validated software.
- [GHSA-m2q9-6pwf-w529](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-m2q9-6pwf-w529) - Fixed hardware notices on Device, Device Type, and Inventory Item pages ignoring object-level permission constraints.
- [GHSA-7qfg-92xp-h466](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-7qfg-92xp-h466) - Fixed validated software on Device, Device Type, and Inventory Item pages, including the software validation badge, ignoring object-level permission constraints.
- [GHSA-q5gv-ggx2-83h6](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/security/advisories/GHSA-q5gv-ggx2-83h6) - Fixed contracts on Device pages ignoring object-level permission constraints.

### Dependencies

- [#668](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/668) - Dropped support for Python 3.10.

## [v3.2.5 (2026-11-12)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v3.2.5)

### Added

- [#609](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/609) - Added tag support to the bulk edit forms for Hardware Notice, Validated Software, Contract, CVE, and Vulnerability objects.
- [#609](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/609) - Added a selectable (non-default) tags column to the Hardware Notice and Validated Software list views.

### Fixed

- [#609](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/609) - Fixed tags being silently discarded when creating or editing Validated Software, CVE, and Vulnerability objects in the UI. Their forms declared a `tags` field but omitted `"tags"` from an explicit `Meta.fields`, so Django's `_save_m2m()` never persisted the selection.
- [#609](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/609) - Fixed the Contract list view showing the tags column by default. Tags are now available but hidden, matching the other Lifecycle Management list views.
- [#657](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/657) - Corrected typo `unsuported` in "Device Hardware Notice Report" graph.

### Dependencies

- [#657](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/657) - Widened range of permitted versions of `numpy` dependency to permit 2.x versions as well.

### Housekeeping

- Rebaked from the cookie `nautobot-app-v2.7.3`.

## [v3.2.4 (2026-05-01)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v3.2.4)

### Added

- [#566](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/566) - Added a "fix_cve_severities" management command to standardize existing CVE severity values.

### Fixed

- [#566](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/566) - Fixed the NIST CVE Job to use standardized values for severity.

### Documentation

- Fixed a link to the NIST CVE API website in the documentation.

## [v3.2.3 (2026-02-18)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v3.2.3)

### Fixed

- [#554](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/554) - Fixed an issue rendering Validated Software in the UI before running the job to migrate to the core models.

## [v3.2.2 (2026-01-23)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v3.2.2)

### Housekeeping

- [#544](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/544) - Updated pycountry to 24.6.1 to eliminate deprecated pkg_resources API usage.
- [#547](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/547) - Updated django-debug-toolbar to 4.4.0 to fix import errors.

## [v3.2.1 (2025-12-08)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v3.2.1)

### Changed

- [#512](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/512) - Allowed cloning of validated software objects.

### Fixed

- [#528](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/528) - Fixed filter and filter test bugs.

### Housekeeping

- [#490](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/490) - Refactored DeviceHardwareNoticeResult, DeviceSoftwareValidationResult, InventoryItemSoftwareValidationResult model related UI views to use `NautobotUIViewSet`.
- [#494](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/494) - Refactored HardwareLCM,ValidatedSoftwareLCM,ContractLCM,ProviderLCM,CVELCM,VulnerabilityLCM model related UI views to use `UI component framework`.
- [#498](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/498) - Updated generate_dlm_test_data management command for DLM v3.
- [#498](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/498) - Added --flush argument to generate_dlm_test_data management command.
- [#498](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/498) - Added change logging to generate_dlm_test_data management command.
- [#506](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/506) - Update any call to `get_extra_context` to call super of the method first.
- Rebaked from the cookie `nautobot-app-v2.7.0`.
- Rebaked from the cookie `nautobot-app-v2.7.1`.
- Rebaked from the cookie `nautobot-app-v2.7.2`.

## [v3.2.0 (2025-10-24)](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/releases/tag/v3.2.0)

### Added

- [#483](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/483) - Added support for ArubaOS and PanOS in NIST CVE with netutils update 1.14.1.

### Fixed

- [#468](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/468) - Update the netutils version to be minimum of 1.14.1 to fix the cisco_nxos scan in NIST.
- [#479](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/479) - Restore the Software valid/invalid panel for Device and InventoryItem objects with an assigned Software version, which was erroneously removed in version 3.0.
- [#481](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/481) - Fixes UI forms that displayed fields linked to the deprecated DLM models.

### Documentation

- [#459](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/459) - Adds an entry to the FAQ explaining the solution to the DLM 3.x `AttributeError` when navigating to the Device and Inventory Item list views.
- [#477](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/477) - Updates multiple screenshots to reflect changes to the UI and show core model references.
- [#485](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/485) - Added Analytics GTM template override only to the public ReadTheDocs build.

### Housekeeping

- [#495](https://github.com/nautobot/nautobot-app-device-lifecycle-mgmt/issues/495) - Fixed template linting issues identified by Django Lint.
- Rebaked from the cookie `nautobot-app-v2.5.1`.
- Rebaked from the cookie `nautobot-app-v2.6.0`.
