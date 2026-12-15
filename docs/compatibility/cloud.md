# Compatibility Matrix: Cloud API

> Generated 2026-12-16 by `scripts/compat_matrix.py` · emulator 0.3.8.dev0 · [franklinwh-cloud](https://github.com/david2069/franklinwh-cloud) 0.7.2

The emulator's simulated FranklinWH Cloud API ([Cloud API](../cloud-api.md)): every endpoint and `sendMqtt` command type that the official app's captures, franklinwh-cloud or the emulator itself know of. It never contacts the real cloud. Full means a test compares the reply's fields with the app's captures (HTTP Toolkit captures of the official app, user and installer; kept privately, not in this repository; their dates are not recorded here). That is what one account returned, not a FranklinWH specification, and not a certification. Statuses are defined in the [overview](index.md).

## Summary

| Table | Full | Partial | Not implemented (feasible) |
|---|---|---|---|
| Endpoints | 102 of 158 (65 %) | 43 of 158 (27 %) | 13 of 158 (8 %) |
| sendMqtt cmdTypes | 7 of 11 (64 %) | 4 of 11 (36 %) | 0 of 11 (0 %) |

Endpoints are counted by method and path. Not feasible and out of scope: none.

## Endpoints

| Method | Path | Status | In the app's captures | Called by franklinwh-cloud | Checked by |
|---|---|---|---|---|---|
| GET | `/api-energy/electric/getFhpElectricData` | Partial |  | yes |  |
| GET | `/api-energy/power/getFhpPowerByDay` | Partial |  | yes |  |
| ? | `/api-smart/ai/assistant/dispatch/explanation` | Not implemented (feasible) |  | yes |  |
| POST | `/api-smart/terminal/askQuestion` | Partial |  | yes |  |
| POST | `/api-smart/terminal/feedback` | Partial |  |  |  |
| GET | `/api-smart/terminal/recommendQuestion` | Partial |  | yes |  |
| ? | `/hes-gateway/common/country/selectRunLogList` | Not implemented (feasible) |  | yes |  |
| GET | `/hes-gateway/common/getAccessoryList` | Partial |  | yes |  |
| GET | `/hes-gateway/common/getDeviceRealTimeData` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/common/getMaintenanceInfo` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/common/getPageByTypeList` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/common/getPowerCapConfigList` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/common/obtainGeographyList` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/common/selectDeviceRunLogList` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/common/v2/obtainUrlByKey` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/manage/app/message/fcmToken/updateManage` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/app/message/selectPushUnreadCount` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/component/progressOrderCount` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getAppGlobalConfig` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getCommunicationOptimization` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getDeviceCompositeInfo` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getDeviceInfoV2` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getDeviceUpgradeResult` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getEquipmentList` | Partial |  | yes |  |
| GET | `/hes-gateway/manage/getEquipmentLocationDetail` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getHotSpotInfo/v2` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getOffGridFlag` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/getPersonalInfo` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/listUpgradeSteps` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/message/selectMessage` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/obtainAgateInfo` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/obtainApowersInfo` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectAppGatewayList` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectAppGatewayStatus` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectCountriesList` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectDeviceOverallInfo` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectGatewayPowerAlarm` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectIotGatewayInstall` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectProgramFlag` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectSimBtn` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/selectStatesList` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| POST | `/hes-gateway/manage/sendMqtt` | Partial |  |  |  |
| GET | `/hes-gateway/manage/solar/selectAnyOneSolarOpen` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/tipForUploadingPictures` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/manage/tou/getEntranceInfo` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| POST | `/hes-gateway/manage/tou/getGatewayTouListV2` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| POST | `/hes-gateway/manage/v2/loginOut` | Full | yes |  | [`test_cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_installer.py) |
| GET | `/hes-gateway/newApi/api-user/app/resource/getUserResources` | Partial |  |  |  |
| GET | `/hes-gateway/newApi/api-user/app/resource/getUserResources/v2` | Partial |  | yes |  |
| ? | `/hes-gateway/terminal/aiDispatch/checkAiDispatchInvitation` | Not implemented (feasible) |  | yes |  |
| ? | `/hes-gateway/terminal/aiDispatch/getAiDispatchSummary` | Not implemented (feasible) |  | yes |  |
| ? | `/hes-gateway/terminal/aiDispatch/getAiOfflineDisableFlag` | Not implemented (feasible) |  | yes |  |
| GET | `/hes-gateway/terminal/appObtainAdvertiseLst` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/backupHistorySummary` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/bill/electric/selectBenefitInfo` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/chargePowerDetails` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/chargePowerTotal` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| ? | `/hes-gateway/terminal/checkUserVppEligibility` | Not implemented (feasible) |  | yes |  |
| GET | `/hes-gateway/terminal/countLoad` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/electricStatistics` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/feedback/whetherPopUp` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/getAppGlobalConfig` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/getCompliance` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getDeviceCompositeInfo` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/getDeviceInfo` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getDeviceInfoV2` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/getEquipmentLocationDetail` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getGatewaySystemSetting` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getHomeGatewayList` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/getHotSpotInfo` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getHotSpotInfo/v2` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getIotAccessoryList` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/getOffGridFlag` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getPersonalInfo` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| POST | `/hes-gateway/terminal/getProvincesListBYGatewayId` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/getShowTip` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/getWarnFlagNotice` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/initialize/appUserOrInstallerLogin` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/initialize/selectTerStartupPage` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/iotChargePowers` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/iotDayPowerStatistics` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| ? | `/hes-gateway/terminal/ja12/queryComplianceCapacity` | Not implemented (feasible) |  | yes |  |
| GET | `/hes-gateway/terminal/listAppUserDevice` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/listDeviceMessagesByType` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/message/selectMessage` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/newCompliance/getComplianceDetailById` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/newCompliance/getComplianceNameList` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/nps/getNpsShowTip` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/obtainAgateInfo` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/obtainApowersInfo` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| ? | `/hes-gateway/terminal/queryProgramDetails` | Not implemented (feasible) |  | yes |  |
| GET | `/hes-gateway/terminal/recommend/recommendFlag` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/selectDeviceOverallInfo` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/selectEventClassification` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/selectGatewayAlarm` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/selectIotGenerator` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/selectIotUserRuntimeDataLog` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/selectOffgrid` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/selectProgramFlag` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/selectSimBtn` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/selectTerPushMessageList` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/selectTerPushMessageListApp` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/selectTerPushMessageUnread` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/selectTerPushMessageUnreadCount` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/selectTerPushMessageV2` | Partial |  |  |  |
| GET | `/hes-gateway/terminal/selectWorkingHours` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/sendMqtt` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/setEventPushToUser` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/sim/cardShow` | Partial |  |  |  |
| GET | `/hes-gateway/terminal/site/check/OverlapSite` | Partial |  |  |  |
| GET | `/hes-gateway/terminal/site/get/DeviceDetail` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/site/get/SiteDetail` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/site/list/siteAndDeviceInfo` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/site/update/DeviceDetail` | Partial |  |  |  |
| POST | `/hes-gateway/terminal/site/update/SiteDetail` | Partial |  |  |  |
| ? | `/hes-gateway/terminal/smartAssistant` | Not implemented (feasible) |  | yes |  |
| GET | `/hes-gateway/terminal/solar/selectAnyOneSolarOpen` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/span/getSpanSetting` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| ? | `/hes-gateway/terminal/span/getSpanSettings` | Not implemented (feasible) |  | yes |  |
| GET | `/hes-gateway/terminal/system/getSystemSetting` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| ? | `/hes-gateway/terminal/system/updateSystemSetting` | Not implemented (feasible) |  | yes |  |
| POST | `/hes-gateway/terminal/tou/calculate/expected/earnings` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/tou/getBonusInfo` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| POST | `/hes-gateway/terminal/tou/getCustomEnergyDispatchList` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/tou/getEntranceInfo` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| POST | `/hes-gateway/terminal/tou/getGatewayTouList` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/tou/getGatewayTouListV2` | Partial |  | yes |  |
| ? | `/hes-gateway/terminal/tou/getIotTouDetailById` | Not implemented (feasible) |  | yes |  |
| POST | `/hes-gateway/terminal/tou/getPcsHintInfo` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/tou/getPowerControlSetting` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/tou/getRecommendEnergyDispatchList` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/tou/getTariffDetailByIdV2` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/tou/getTariffListByCompanyId` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/tou/getTouCompanyListPageV2` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/tou/getTouDispatchDetail` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/tou/getVppTipForUpdateTou` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/tou/notify/ai/cache` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| POST | `/hes-gateway/terminal/tou/saveTouDispatch` | Partial |  | yes |  |
| ? | `/hes-gateway/terminal/tou/saveTouDispatchUseTemplate` | Not implemented (feasible) |  | yes |  |
| POST | `/hes-gateway/terminal/tou/setPowerControl` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/tou/setPowerControlV2` | Partial |  |  |  |
| POST | `/hes-gateway/terminal/tou/updateSocV2` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/tou/updateTouMode` | Partial |  |  |  |
| POST | `/hes-gateway/terminal/tou/updateTouModeV2` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/updateIotGenerator` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/updateOffgrid` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/updateTerPushMessageReadByType` | Full | yes |  | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| POST | `/hes-gateway/terminal/updateTerUserFcmToken` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| POST | `/hes-gateway/terminal/v2/loginOut` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/v2/queryTerminalUserInfo` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/v2/warrantyInfo` | Full | yes | yes | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| GET | `/hes-gateway/terminal/weather/getCurrentBriefWeather` | Full | yes | yes | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| GET | `/hes-gateway/terminal/weather/getProgressingStormList` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/weather/getStormList` | Partial |  | yes |  |
| GET | `/hes-gateway/terminal/weather/getStormSetting` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/weather/setAdvanceBackupTime` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/weather/setStormNotice` | Partial |  | yes |  |
| POST | `/hes-gateway/terminal/weather/switchStorm` | Partial |  | yes |  |

## sendMqtt cmdTypes

| cmdType | Status | Checked by |
|---|---|---|
| 203 | Partial |  |
| 211 | Partial |  |
| 311 | Partial |  |
| 315 | Full | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| 317 | Full | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| 327 | Full | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| 335 | Full | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| 337 | Full | [`test_cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_app.py) |
| 339 | Full | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| 341 | Full | [`test_cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_cloud_more.py) |
| 353 | Partial |  |

## How each status is decided

- **Full:** served, and a test compares the reply's fields with the app's captures.
- **Partial:** served (the emulator answers it), with no field check against a capture.
- **Not implemented (feasible):** franklinwh-cloud calls it and the emulator answers that it is not emulated yet (listed under `unserved` on the monitor). A method of `?` means the library source does not say which; neither was served.

## Sources

- franklinwh-cloud 0.7.2: [repository](https://github.com/david2069/franklinwh-cloud), [changelog](https://github.com/david2069/franklinwh-cloud/blob/main/CHANGELOG.md), [issues](https://github.com/david2069/franklinwh-cloud/issues). Its paths are read from the installed package's source.
- Emulator: [`cloud.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/src/franklinwh_emulator/cloud.py), [`cloud_app.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/src/franklinwh_emulator/cloud_app.py), [`cloud_more.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/src/franklinwh_emulator/cloud_more.py), [`cloud_installer.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/src/franklinwh_emulator/cloud_installer.py); test results in [`tests/results/`](https://github.com/david2069/franklinwh-gateway-emulator/tree/main/tests/results); [issues](https://github.com/david2069/franklinwh-gateway-emulator/issues) (Cloud API: [#295](https://github.com/david2069/franklinwh-gateway-emulator/issues/295), [#316](https://github.com/david2069/franklinwh-gateway-emulator/issues/316)).
