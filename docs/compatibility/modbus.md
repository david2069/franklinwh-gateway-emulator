# Compatibility Matrix: Modbus TCP

> Generated 2026-12-06 by `scripts/compat_matrix.py` · emulator 0.3.4.dev0 · [franklinwh-modbus](https://github.com/david2069/franklinwh-modbus) 0.16.0

The aGate's Modbus TCP server (port 502) as franklinwh-modbus records it: every behaviour in its `firmware_quirks.json` (SunSpec model quirks and the extension registers) and every point of its 17000–17099 map, with the emulator's status on each firmware it emulates. Each cell gives the status and, after the dot, the library's best evidence on that firmware. Full means the emulator models it with a profile setting that [`tests/test_quirks_drift.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_quirks_drift.py) ties to a measured or documented observation, or (17000 block) a test checks the measured behaviour. One site's measurement is what that site returned, not a FranklinWH specification; this is not a certification. Statuses are defined in the [overview](index.md).

## Firmware

| Firmware | Emulator profile |
|---|---|
| V10R01B04D00 | `agate-v10r01b04d00` |
| V12R02B60D00 | `agate-v12r02b60d00-candidate` |
| V12R02B65D00 | `agate-v12r02b65d00-candidate` |

## Summary

| Firmware | Behaviours: Full | Partial | Not implemented (feasible) | 17000 points: Full | Partial | Not implemented (feasible) |
|---|---|---|---|---|---|---|
| V10R01B04D00 | 2 of 73 (3 %) | 71 of 73 (97 %) | 0 of 73 (0 %) | 0 of 50 (0 %) | 0 of 50 (0 %) | 0 of 50 (0 %) |
| V12R02B60D00 | 12 of 73 (16 %) | 61 of 73 (84 %) | 0 of 73 (0 %) | 5 of 50 (10 %) | 45 of 50 (90 %) | 0 of 50 (0 %) |
| V12R02B65D00 | 1 of 73 (1 %) | 72 of 73 (99 %) | 0 of 73 (0 %) | 5 of 50 (10 %) | 45 of 50 (90 %) | 0 of 50 (0 %) |

A dash means the library records nothing on that firmware and the emulator does not serve it.

## Behaviours (firmware_quirks.json)

| Behaviour | Point | V10R01B04D00 | V12R02B60D00 | V12R02B65D00 | How the emulator handles it |
|---|---|---|---|---|---|
| `alarm_points_quiet` | M701 Alrm, M713 Sta, M714 PrtAlrms/DCAlrm, M502 Evt/EvtVend | Partial · measured | Partial · measured | Partial | alarm and status points follow SunSpec semantics on grid events, a documented decision ([What is emulated](../emulated.md)) |
| `ext_15000` | Extension register 15000 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15000_15043_block` | Extension registers 15000-15043 (various) | Partial · measured | Full · measured | Partial | V10R01B04D00: `ext_static` off by default (opt-in); V12R02B60D00: `ext_static`; V12R02B65D00: `ext_static` assumed: as V12R02B60D00; not measured on V12R02B65D00 |
| `ext_15001` | Extension register 15001 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15002` | Extension register 15002 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15003` | Extension register 15003 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15004` | Extension register 15004 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15005` | Extension register 15005 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15006` | Extension register 15006 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15007` | Extension register 15007 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15008` | Extension register 15008 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15009` | Extension register 15009 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15010` | Extension register 15010 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15011` | Extension register 15011 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15012` | Extension register 15012 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15013_battery_power` | Extension register 15013 (int16, W) | Partial · measured | Partial · measured | Partial | served |
| `ext_15014` | Extension register 15014 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15015` | Extension register 15015 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15016_status` | Extension register 15016 (uint16) | Partial · measured | Partial · measured | Partial | `islanded_15016` off by default (opt-in) |
| `ext_15017` | Extension register 15017 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15018` | Extension register 15018 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15019` | Extension register 15019 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15020` | Extension register 15020 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15021` | Extension register 15021 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15022` | Extension register 15022 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15023` | Extension register 15023 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15024` | Extension register 15024 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15025` | Extension register 15025 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15026` | Extension register 15026 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15027` | Extension register 15027 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15028` | Extension register 15028 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15029` | Extension register 15029 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15030` | Extension register 15030 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15031` | Extension register 15031 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15032` | Extension register 15032 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15033` | Extension register 15033 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15034` | Extension register 15034 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15035_soc` | Extension register 15035 (uint16) | Partial · measured | Partial · measured | Partial | served |
| `ext_15036` | Extension register 15036 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15037` | Extension register 15037 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15038` | Extension register 15038 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15039` | Extension register 15039 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15040` | Extension register 15040 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15041` | Extension register 15041 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15042` | Extension register 15042 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15043` | Extension register 15043 (uint16 raw) | Partial · measured | Partial · measured | Partial | served |
| `ext_15500_15501_pv_installed` | Extension registers 15500 PVUse, 15501 apBoxPVUse (uint16 flags) | Partial | Full · measured | Partial | V10R01B04D00: `ext_static` off by default (opt-in); V12R02B60D00: `ext_static`; V12R02B65D00: `ext_static` assumed: as V12R02B60D00; not measured on V12R02B65D00 |
| `ext_15502_15505_pv_power` | Extension registers 15502 PVOutputP, 15503-15505 (uint16, W) | Partial | Partial · measured | Partial | served |
| `ext_15506_home_load` | Extension register 15506 LoadActiveP (uint16, W) | Partial · measured | Partial · measured | Partial | V10R01B04D00: profile flag `quantize_w` = 100; V12R02B60D00: profile flag `quantize_w` = 100; known mismatch: measured about 1 W [#417](https://github.com/david2069/franklinwh-gateway-emulator/issues/417); V12R02B65D00: profile flag `quantize_w` = 100; known mismatch: measured about 1 W on V12R02B60D00 [#417](https://github.com/david2069/franklinwh-gateway-emulator/issues/417) |
| `ext_15507_15509_writes` | Extension registers 15507-15509 | Partial | Partial · measured | Partial | writes acknowledged and discarded (device.py) |
| `ext_15507_mode_values` | Extension register 15507 OnGridMode (uint16 enum) | Partial | Partial · measured | Partial | 15507 serves the site's native mode (1/2/3) |
| `ext_15508_self_reserve` | Extension register 15508 SelfReserve (uint16, %) | Partial · measured | Partial · measured | Partial | served |
| `ext_15509_tou_reserve` | Extension register 15509 (uint16, %) | Full · measured | Full · measured | Partial | V10R01B04D00: `tou_reserve_mirrors_self`; V12R02B60D00: `tou_reserve_mirrors_self`; V12R02B65D00: `tou_reserve_mirrors_self` assumed: as V12R02B60D00; not measured on V12R02B65D00 |
| `ext_15510_15513_pv_energy` | Extension registers 15510-15511 PVOutputWh, 15512-15513 proxOutputWh (uint32 high/low, Wh) | Partial · measured | Partial · measured | Partial | served |
| `ext_16000_home_load_hires` | Extension register 16000 (uint16, W) | Partial · measured | Partial · measured | Partial | served |
| `ext_16001_reserve` | Extension register 16001 (uint16, %) | Full · measured | Full · measured | Full · measured | `reserve_16001` |
| `ext_16002_value` | Extension register 16002 (uint16, %) | Partial · inferred | Partial · measured | Partial | served |
| `ext_unpopulated_ranges` | Extension ranges 15044-15099, 15514-15599, 16003-16099 | Partial | Full · measured | Partial | V10R01B04D00: `ext_read_end` off by default (opt-in); V12R02B60D00: `ext_read_end`; V12R02B65D00: `ext_read_end` assumed: as V12R02B60D00; not measured on V12R02B65D00 |
| `m701_mnalrminfo` | M701 MnAlrmInfo (PDU 193, string, 16 registers) | Partial · measured | Partial · measured | Partial | served from the V10R01B04D00 scan baseline |
| `m701_throttle_points` | M701 ThrotPct (PDU 180, uint16), ThrotSrc (PDU 181, bitfield32) | Partial · measured | Partial · measured | Partial | profile flag `throtpct_unimplemented` = True |
| `m702_wmax_write` | M702 WMax | Partial | Partial · measured | Partial | profile flag `discard_m702_settings` = True |
| `m704_wset_negative_refused` | M704 WSet (int32, WSet_SF 0, PDU 320-321 at base 0) | Partial | Full · measured | Partial · measured | V10R01B04D00: `refuse_charge` off by default (opt-in); V12R02B60D00: `refuse_charge`; V12R02B65D00: `refuse_charge` assumed: M704 WSet charge refused is measured on V12R02B65D00; the WSetPct range is V12R02B60D00's |
| `m704_wset_sign` | M704 WSet (int32, WSet_SF 0, PDU 320-321 at base 0) | Partial | Full · measured | Partial · reported | V10R01B04D00: `wset_positive_charge` assumed: no V10 measurement; SunSpec's sign, as measured on V12; V12R02B60D00: `wset_positive_charge`; V12R02B65D00: `wset_positive_charge` assumed: as V12R02B60D00; on V12R02B65D00 a discharge refused with exception 3 is only reported |
| `m704_wsetpct_accepted_range` | M704 WSetPct (int16, WSetPct_SF -1, PDU 324 at base 0) | Partial · measured | Full · measured | Partial | V10R01B04D00: `refuse_charge` off by default (opt-in); V12R02B60D00: `refuse_charge`; V12R02B65D00: `refuse_charge` assumed: M704 WSet charge refused is measured on V12R02B65D00; the WSetPct range is V12R02B60D00's |
| `m704_wsetpct_sign` | M704 WSetPct (int16, WSetPct_SF -1, PDU 324 at base 0) | Partial | Full · measured | Partial | V10R01B04D00: `wsetpct_positive_discharge` assumed: franklinwh-modbus FRANKLINWH_SUNSPEC_QUIRKS.md (V10 era); not in firmware_quirks.json; V12R02B60D00: `wsetpct_positive_discharge`; V12R02B65D00: `wsetpct_positive_discharge` assumed: as V12R02B60D00; not measured on V12R02B65D00 |
| `m704_wsetrvrttms_reversion` | M704 WSetRvrtTms, WSetPctRvrt | Partial · measured | Full · measured | Partial | V10R01B04D00: `reversion_inverted` off by default (opt-in); V12R02B60D00: `reversion_inverted`; V12R02B65D00: `reversion_inverted` assumed: as V12R02B60D00; not measured on V12R02B65D00 |
| `m713_soc_resolution` | M713 SoC | Partial | Partial | Partial · measured | profile flag `soc_whole_percent` = True |
| `m714_dca` | M714 DCA (1047) and Prt.1.DCA (1072), int16, DCA_SF | Partial · measured | Partial · measured | Partial | profile flag `m714_dca_zero` = True |
| `m714_dcv_tmp` | M714 Prt.1.DCV (1073, uint16, DCV_SF), Prt.1.Tmp (1083, int16, Tmp_SF) | Partial · reported | Partial · measured | Partial | served from the site model |
| `m714_port_block` | M714 port 1 block (1062-1086): PrtTyp, IDStr, DCW, DCWhInj, DCWhAbs, DCSta, DCAlrm | Partial | Partial · measured | Partial | profile flag `m714_port_zero` = True |
| `m715_controller_heartbeat` | M715 ControllerHb (PDU 1092 at base 0) | Partial · reported | Partial · measured | Partial | profile flag `discard_controller_hb` = True |
| `pdu_40000_write_response_address` | Write responses at PDU 40000+ | Partial | Full · measured | Partial | V10R01B04D00: `write_echo_base0` off by default (opt-in); V12R02B60D00: `write_echo_base0`; V12R02B65D00: `write_echo_base0` assumed: as V12R02B60D00; not measured on V12R02B65D00 |
| `sunspec_map_at_pdu_40000` | SunSpec map, PDU 40000+ | Partial · measured | Full · measured | Partial | V10R01B04D00: `base_aliases` off by default (opt-in); V12R02B60D00: `base_aliases`; V12R02B65D00: `base_aliases` assumed: as V12R02B60D00; not measured on V12R02B65D00 |

## 17000–17099 block (franklinwh_17000.json)

| Address | Name | Library status | Library firmware | V10R01B04D00 | V12R02B60D00 | V12R02B65D00 | Test |
|---|---|---|---|---|---|---|---|
| 17000 | `WMaxRtg` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17001 | `StorCnt` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17002 | `SysStorW` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17003 | `PVW` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17004 | `Unk17004` | UNKNOWN | V12R02B60D00 | — | Partial | Partial |  |
| 17005 | `SysStorACV` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17006 | `Pad17006` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17008 | `StorHz` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17009 | `StorInvSt` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17010 | `StorW` | CONFIRMED | V12R02B60D00, V12R02B65D00 | — | Partial | Partial |  |
| 17011 | `StorACV` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17012 | `StorDCV` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17013 | `StorSoC` | CONFIRMED | V12R02B60D00, V12R02B65D00 | — | Partial | Partial |  |
| 17014 | `StorSt` | CONFIRMED | V12R02B60D00, V12R02B65D00 | — | Partial | Partial |  |
| 17015 | `Unk17015` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17016 | `Unk17016` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17017 | `Unk17017` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17019 | `Pad17019` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17022 | `DispEna` | TESTED | V12R02B60D00, V12R02B65D00 | — | Full | Full | [`test_block_17000.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_block_17000.py) |
| 17023 | `DispMod` | TESTED | V12R02B60D00, V12R02B65D00 | — | Full | Full | [`test_block_17000.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_block_17000.py) |
| 17024 | `DispW` | TESTED | V12R02B60D00, V12R02B65D00 | — | Full | Full | [`test_block_17000.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_block_17000.py) |
| 17025 | `DispTmOut` | TESTED | V12R02B60D00, V12R02B65D00 | — | Full | Full | [`test_block_17000.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_block_17000.py) |
| 17027 | `DispSoC` | TESTED | V12R02B60D00, V12R02B65D00 | — | Full | Full | [`test_block_17000.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_block_17000.py) |
| 17028 | `Unk17028` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17029 | `Unk17029` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17031 | `Unk17031` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17032 | `Unk17032` | GUESS | V12R02B60D00 | — | Partial | Partial |  |
| 17033 | `Unk17033` | UNKNOWN | V12R02B60D00 | — | Partial | Partial |  |
| 17034 | `Unk17034` | UNKNOWN | V12R02B60D00 | — | Partial | Partial |  |
| 17035 | `Unk17035` | UNKNOWN | V12R02B60D00 | — | Partial | Partial |  |
| 17036 | `Unk17036` | UNKNOWN | V12R02B60D00 | — | Partial | Partial |  |
| 17037 | `Pad17037` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17044 | `WHRtg` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17045 | `WChaRtg?` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17046 | `WDisChaRtg?` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17047 | `Pad17047` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17049 | `WRtg17049` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17050 | `WRtg17050` | CONSISTENT | V12R02B60D00 | — | Partial | Partial |  |
| 17051 | `Pad17051` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17053 | `InvW` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17054 | `InvVar` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17055 | `InvV` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17056 | `Pad17056` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17058 | `Hz` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17059 | `WL1` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17060 | `Pad17060` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17062 | `VarL1` | CONFIRMED | V12R02B60D00 | — | Partial | Partial |  |
| 17063 | `Pad17063` | ZERO | V12R02B60D00 | — | Partial | Partial |  |
| 17065 | `ActResvPct` | CONSISTENT | V12R02B60D00, V12R02B65D00 | — | Partial | Partial | [`test_block_17000.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_block_17000.py) |
| 17066 | `Pad17066` | ZERO | V12R02B60D00 | — | Partial | Partial |  |

## Sources

- [`firmware_quirks.json`](https://github.com/david2069/franklinwh-modbus/blob/v0.16.0/franklinwh_modbus/firmware_quirks.json) and [`registers/franklinwh_17000.json`](https://github.com/david2069/franklinwh-modbus/blob/v0.16.0/franklinwh_modbus/registers/franklinwh_17000.json) (v0.16.0); [changelog](https://github.com/david2069/franklinwh-modbus/blob/main/CHANGELOG.md); [issues](https://github.com/david2069/franklinwh-modbus/issues); the 17000 registers: [modbus#157](https://github.com/david2069/franklinwh-modbus/issues/157).
- Emulator: [`profiles.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/src/franklinwh_emulator/profiles.py) (`QUIRK_BASIS`, `QUIRK_ASSUMED`), [`device.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/src/franklinwh_emulator/device.py); [What is emulated](../emulated.md); test results in [`tests/results/`](https://github.com/david2069/franklinwh-gateway-emulator/tree/main/tests/results); [issues](https://github.com/david2069/franklinwh-gateway-emulator/issues).
