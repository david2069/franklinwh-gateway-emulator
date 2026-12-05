# Compatibility Matrix: Direct Connect

> Generated 2026-12-06 by `scripts/compat_matrix.py` · emulator 0.3.4.dev0 · [franklinwh-direct-connect-api](https://github.com/david2069/franklinwh-direct-connect-api) 0.10.0

Every cmdType the Direct Connect library catalogues, and what the emulator does with it on each firmware it emulates. The emulator **conforms to the documented API** where a row says Full: its reply has the keys, key kinds and opt/result/reason codes the library recorded on the reference aGate for that firmware. It is not a certification, and one site's recording is what that site returned, not a specification. Statuses are defined in the [overview](index.md).

## Firmware and recordings

| Firmware | Emulator profile | Library recordings | Emulator conformance run |
|---|---|---|---|
| V12R02B30D06_260304 | `agate-v10r01b04d00` | 2026-06-19: packet capture, official app driving the reference aGate | [`2026-12-03_402_dc_keyset_drift_test.txt`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/results/2026-12-03_402_dc_keyset_drift_test.txt) ([#402](https://github.com/david2069/franklinwh-gateway-emulator/issues/402)) |
| V12R02B60D00_260924 | `agate-v12r02b60d00-candidate` | 2026-11-26: read-only live read of the reference aGate, compared key by key with the B30D06 capture; 2026-10-31: read-only live login (1101) of the reference aGate, every key recorded | [`2026-12-03_402_dc_keyset_drift_test.txt`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/results/2026-12-03_402_dc_keyset_drift_test.txt) ([#402](https://github.com/david2069/franklinwh-gateway-emulator/issues/402)) |
| V12R02B65D00_261113 | `agate-v12r02b65d00-candidate` | 2026-12-03: read-only live capture of the reference aGate with this library (two runs, one sample each) | [`2026-12-04_410_dc_b65d00.txt`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/results/2026-12-04_410_dc_b65d00.txt) ([#410](https://github.com/david2069/franklinwh-gateway-emulator/issues/410)) |

## Summary

| Firmware | Reads: Full | Reads: Partial | Reads: Not implemented (feasible) | Writes: Full | Writes: Partial | Writes: Not implemented (feasible) |
|---|---|---|---|---|---|---|
| V12R02B30D06 | 11 of 70 (16 %) | 22 of 70 (31 %) | 37 of 70 (53 %) | 2 of 15 (13 %) | 7 of 15 (47 %) | 4 of 15 (27 %) |
| V12R02B60D00 | 11 of 70 (16 %) | 22 of 70 (31 %) | 37 of 70 (53 %) | 0 of 15 (0 %) | 9 of 15 (60 %) | 4 of 15 (27 %) |
| V12R02B65D00 | 23 of 70 (33 %) | 10 of 70 (14 %) | 37 of 70 (53 %) | 0 of 15 (0 %) | 9 of 15 (60 %) | 4 of 15 (27 %) |

Not feasible: 0 reads, 0 writes (the same on every firmware).

Out of scope: 0 reads, 2 writes (the same on every firmware).

## Reads

| cmdType | Name | Family | V12R02B30D06 | V12R02B60D00 | V12R02B65D00 | Notes |
|---|---|---|---|---|---|---|
| 1101 | `login` | Device, network & cloud | Full | Full | Full |  |
| 1103 | `device_scan` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1105 | `device_check` | Device, network & cloud | Partial | Partial | Full |  |
| 1109 | `wifi_scan` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1111 | `wifi_config` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1113 | `connectivity` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1115 | `device_info` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1117 | `network_interfaces` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1119 | `network_switches` | Device, network & cloud | Full | Full | Full |  |
| 1121 | `cloud_config` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1123 | `agate_serial` | Device, network & cloud | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1201 | `time_location` | Time, grid policy & DER | Partial | Partial | Full |  |
| 1203 | `grid_policy` | Time, grid policy & DER | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1205 | `der_comms` | Time, grid policy & DER | Partial | Partial | Partial | On V12R02B65D00 a 1205 read got no reply and the aGate was unreachable for about 2 minutes; cause not established [api#73](https://github.com/david2069/franklinwh-direct-connect-api/issues/73) |
| 1207 | `unknown_1207` | Time, grid policy & DER | Partial | Partial | Partial |  |
| 1209 | `unknown_1209` | Time, grid policy & DER | Partial | Partial | Partial |  |
| 1211 | `grid_ov_trip` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1213 | `grid_of_trip` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1215 | `grid_power_factor` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1217 | `grid_qv_mode` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1219 | `grid_pv_mode` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1221 | `grid_pf_mode` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1223 | `grid_reconnect` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1225 | `grid_dc_inject` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1227 | `grid_ride_through` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1229 | `grid_batt_access` | Grid settings (trips, curves, ramps) | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1251 | `grid_compliance_main` | Grid compliance blocks | Partial | Partial | Partial |  |
| 1253 | `grid_compliance_id` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1255 | `grid_compliance_es_voltage` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1257 | `grid_compliance_es_reconnect` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1259 | `grid_compliance_ui_mode` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1261 | `grid_compliance_ov_trip` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1263 | `grid_compliance_const_pf` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1265 | `grid_compliance_const_q` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1267 | `grid_compliance_pv_curve` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1269 | `grid_compliance_qp_curve` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1271 | `grid_compliance_qv_curve` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1273 | `grid_compliance_pf_droop` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1275 | `grid_compliance_ramp` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1277 | `grid_compliance_fast_reconnect` | Grid compliance blocks | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1301 | `power_flow` | Live power flow | Full | Full | Full |  |
| 1303 | `energy_history` | Live power flow | Partial | Partial | Partial |  |
| 1401 | `smart_circuit_schedule` | Modes & smart circuits | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1403 | `mode_config` | Modes & smart circuits | Partial | Partial | Full |  |
| 1405 | `mode_soc` | Modes & smart circuits | Partial | Partial | Full |  |
| 1407 | `tou_schedule` | Modes & smart circuits | Partial | Partial | Full |  |
| 1409 | `smart_circuits` | Modes & smart circuits | Full | Full | Full |  |
| 1411 | `smart_circuit_meter` | Modes & smart circuits | Full | Full | Full |  |
| 1501 | `firmware_deliver` | Firmware / OTA | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1503 | `firmware_upgrade` | Firmware / OTA | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1701 | `install_profile` | Install, run status & control | Full | Full | Full |  |
| 1703 | `power_electronics` | Install, run status & control | Partial | Partial | Full |  |
| 1705 | `battery_cells` | Install, run status & control | Partial | Partial | Full |  |
| 1707 | `ibg_run_status` | Install, run status & control | Partial | Partial | Full |  |
| 1709 | `relay_status` | Install, run status & control | Partial | Partial | Full |  |
| 1721 | `device_control` | Install, run status & control | Partial | Partial | Partial |  |
| 1723 | `offgrid` | Install, run status & control | Full | Full | Full |  |
| 1725 | `mode_list` | Install, run status & control | Full | Full | Full |  |
| 1727 | `mode_page` | Install, run status & control | Partial | Partial | Partial |  |
| 1801 | `battery_inhibit` | Battery & device state | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1821 | `debug_mode` | Battery & device state | Partial | Partial | Partial |  |
| 1823 | `unknown_1823` | Battery & device state | Partial | Partial | Partial |  |
| 1825 | `unknown_1825` | Battery & device state | Partial | Partial | Partial |  |
| 1827 | `ibg_state` | Battery & device state | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | served as `reason:4` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1829 | `event_block` | Battery & device state | Full | Full | Full |  |
| 1831 | `battery_modules` | Battery & device state | Partial | Partial | Full |  |
| 1833 | `device_firmware` | Battery & device state | Partial | Partial | Full |  |
| 1835 | `device_states` | Battery & device state | Partial | Partial | Full |  |
| 1901 | `generator` | Generator & solar | Full | Full | Full |  |
| 1903 | `solar_pv` | Generator & solar | Full | Full | Full |  |

## Writes

| cmdType | opt | Library name | V12R02B30D06 | V12R02B60D00 | V12R02B65D00 | Notes |
|---|---|---|---|---|---|---|
| 1111 | 1 | `set_wifi` | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) | library 0.10.0 `set_wifi` [#393](https://github.com/david2069/franklinwh-gateway-emulator/issues/393) |
| 1205 | 1 | `set_der_comms` | Partial | Partial | Partial |  |
| 1207 | 1 | `unknown_1207` | Partial | Partial | Partial |  |
| 1209 | 1 | `unknown_1209` | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) |  |
| 1405 | 1 | `set_mode_soc` | Partial | Partial | Partial |  |
| 1409 | 1 | `set_smart_circuit` | Partial | Partial | Partial | recorded on V12R02B30D06 but not sent by the test: it needs the whole smart-circuit block ([#402](https://github.com/david2069/franklinwh-gateway-emulator/issues/402) phase 3) |
| 1501 | 1 | `firmware_deliver` | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) |  |
| 1503 | 1 | `firmware_upgrade` | Not implemented (feasible) | Not implemented (feasible) | Not implemented (feasible) |  |
| 1721 | 1 | `reboot` | Partial | Partial | Partial |  |
| 1723 | 1 | `set_offgrid` | Full | Partial | Partial |  |
| 1727 | 3 | `set_mode` | Full | Partial | Partial |  |
| 1821 | 1 | `set_debug_mode` | Partial | Partial | Partial |  |
| 1823 | 1 | `unknown_1823` | Out of scope | Out of scope | Out of scope | maintenance command (app powerOn); never written on hardware ([CLAUDE.md rule 6](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/CLAUDE.md#critical-rules)), so there is no recording to copy |
| 1825 | 1 | `unknown_1825` | Out of scope | Out of scope | Out of scope | maintenance command (app chargeDevice); never written on hardware ([CLAUDE.md rule 6](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/CLAUDE.md#critical-rules)), so there is no recording to copy |
| 1901 | 1 | `set_generator` | Partial | Partial | Partial |  |

## How each status is decided

- **Full (read):** the emulator serves the cmdType and the library recorded its reply on that firmware; [`tests/test_dc_keysets.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/tests/test_dc_keysets.py) checks keys, kinds and codes on every pull request ([CI](https://github.com/david2069/franklinwh-gateway-emulator/actions/workflows/test.yml)).
- **Partial (read):** served, but the library has no recording on that firmware to check it against.
- **Full (write):** the library recorded the write on that firmware and the test sends it.
- **Partial (write):** the emulator handles the opt (it does not answer `reason:4`); no recording on that firmware to check the reply against.
- **Not implemented (feasible):** answers `reason:4`, the aGate's reply for an unsupported cmdType.
- **Not feasible / Out of scope:** set by hand in `scripts/compat_matrix.py`, with the reason.

## Sources

- Catalogue: [`catalog.py`](https://github.com/david2069/franklinwh-direct-connect-api/blob/v0.10.0/franklinwh_direct_connect_api/catalog.py) (v0.10.0); recordings: [`data/keysets.json`](https://github.com/david2069/franklinwh-direct-connect-api/blob/v0.10.0/franklinwh_direct_connect_api/data/keysets.json); [changelog](https://github.com/david2069/franklinwh-direct-connect-api/blob/main/CHANGELOG.md); [issues](https://github.com/david2069/franklinwh-direct-connect-api/issues).
- Emulator: [`dc_payloads.py`](https://github.com/david2069/franklinwh-gateway-emulator/blob/main/src/franklinwh_emulator/dc_payloads.py); [Direct Connect reference](../DIRECT_CONNECT.md); test results in [`tests/results/`](https://github.com/david2069/franklinwh-gateway-emulator/tree/main/tests/results); [issues](https://github.com/david2069/franklinwh-gateway-emulator/issues).
