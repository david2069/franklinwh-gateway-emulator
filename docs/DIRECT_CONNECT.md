# Direct Connect frontend (TCP/9000)

The aGate's local broker protocol ("sendMqtt" cmdType frames), served from the **same `Site`**
as Modbus. Framing (cipher, len/crc) comes from `franklinwh_direct_connect_api.protocol`, so the emulator and
the client library cannot disagree about the wire format. It is a standard dependency: **every
aGate profile runs a Direct Connect listener** (a free port unless one is given). On a factory
aGate (`setup: factory`, the default) Modbus TCP is off until a `1205` `sunsMdEn` write turns it
on; `setup: in-service` starts with it on (#40).

```bash
franklinwh-emulator serve --port 5020 --dc-port 9000      # factory: Modbus TCP off
franklinwh-direct-connect --host 127.0.0.1 --port 9000 power_flow
```

```python
gw = Gateway(GatewayConfig(id="home", seed=7, dc_port=0))   # 0 = ephemeral; Modbus off until 1205
gw.start(); gw.dc_address                                   # ('127.0.0.1', 5xxxx)
```

```yaml
gateways:
  - id: home
    modbus: {port: 5020}
    directconnect: {port: 9020}
```

Field names, types and units follow real aGate captures. On 2026-10-07, 20 read commands were
diffed against the reference aGate (V12R02B30D06): all 312 top-level keys match, and a test pins
the key sets. See [CALIBRATION.md](CALIBRATION.md#direct-connect-payloads) for what changed.
Earlier sources: The sources are
franklinwh-direct-connect-api's test fixtures, `BACKLOG.md` and `docs/PROTOCOL.md`, and
franklinwh-local-bridge's parsers. Static per-aPower identities (serials, smart-circuit names,
programme ids) come from the DC library's `SyntheticSite`, so one seed gives the same identities
as its default. The library's lite `Emulator` differs by design (`MOCKL…`/`MFHPL…` serials since
library 0.8.0).

## Commands

| Request → reply | What it reports / does | Backed by |
|---|---|---|
| 1101 → 1102 login | The reply the reference aGate sends for the profile's `dc_firmware` (`profiles.DC_FIRMWARE`), in its key order. `IBG_SN` (= the Modbus 701 serial), `protocolVer`, `IBG_VER`, `AWS_VER`, `APP_VER`, `SL_VER`, `METER_VER`, `SyHdVersion` 102, `FHP_NUM`. Lists per aPower: `FHP_SN`, `PE_SN`, `BMS_SN`, `FPGA/DCDC/INV/BMS/BL/TH_VER`. `deviceType` 0 and `threePhasePvPower` 0 on both firmware (23 keys on V12R02B30D06, franklinwh-direct-connect-api FIRMWARE_MAP §2–3); V12R02B60D00_260924 adds the four `*_HW_VER[]` (27 keys). Default profile (`agate-v12r02b65d00-candidate`): V12R02B65D00_261113. `agate-v12r02b60d00-candidate`: V12R02B60D00_260924. `agate-v10r01b04d00`: V12R02B30D06_260304 (capture of 2026-10-07; its list shape is assumed from V12R02B60D00). Its shape, `IBG_VER`, `protocolVer` and `result`/`reason` 0/0 come from franklinwh-direct-connect-api's live login of 2026-10-31. The other version values come from a payload a DC API client (the DC bridge) recorded on 2026-10-20 on the same firmware, not re-read live. That client's stored `result 1, reason -2` answered a second, bare 1101 (`{opt: 0}`), not a login (#94). The DC API is reverse-engineered, so all of this is measured on one site, not vendor-documented. With more than one aPower, three things are inferred separately (no multi-aPower reply has been seen): N entries for N aPowers (shape), entry *i* is aPower id *i*+1 (ordering), and ids are 1..N (naming). A multi-aPower site would settle the ordering with 1102 plus 1833 for each id. | gateway |
| 1301 → 1302 power_flow | `p_uti/p_sun/p_fhp/p_load/p_gen` (W), `soc`, `t_amb`, `mode`/`name` (9 and "" during a 17000 dispatch or an M704 force, #429, #436), `electricity_type` 1, `run_status` (0/1/2, off-grid 5/6/7; 8 Debug Mode and 9 VPP are not emulated), the seven `kwh_*` today, tier arrays (`flat` carries everything, `sharp` 0), `main_sw`, `pro_load`, `fhpSn/fhpSoc/fhpPower`, `infi_status` (list per aPower), `slaver_stat` 4, `elecnet_state`, `offgridreason`. No `devNum` (as on the device). V12R02B60D00 profiles add `v2lModeEnable` and `v2lRunState` (read there on 2026-11-26, one site): V2L Control on, and 0 none or disabled / 1 Standby / 2 Active, as the cloud reports them. | site snapshot, daily totals |
| 1303 → 1304 energy_history | 96 quarter-hour points: `p_uti/p_fhp/p_load/p_gen`, `rec_time`, `pointId`, `kwh_*`, tiers, `date` (echoed), `sectionEngy` (the latest quarter-hour's kWh per channel; zeros on a date with no data, so the key set is the same on every date, inferred), `sno` (days since the gateway's `commissioned` date: the start day on a factory aGate, the reference site's 2024-07-25 by default on an in-service one). History starts when the gateway does, or `history_days` earlier (in-service). `p_load` repeats `p_fhp` (real firmware bug DEF-1303-PLOAD-DUP; `spec` profile fixes it). About 105 days are kept. | site history |
| 1105 → 1106, 1831 → 1832 | `devNum`, `devMap[{id, devSN[, checkResult]}]` per aPower; `isOver` on 1106 only | config |
| 1701 → 1702 install_profile | the key set read on V12R02B30D06 (fwh-local capture, 4 replies); `gridImportLimit` and `csipAuxFallbackExportLimit` only on V12R02B60D00 profiles, where they were read (23 keys; `gridImportLimit` −1, `csipAuxFallbackExportLimit` −1 is plausible, its value not recorded); `ratedGridHz` 1 as read (not decoded). `electricSupply` = `service.main_breaker_a` (63 by default, the reference site's service), `airSwitchCur` = the aGate's air switch (100 on the AU aGate; the model's service rating elsewhere, inferred), `gridExportEnable` 0 when `utility.export` is prohibited, `isPcsDischgEn` = battery export; `fhpRatePower`/`genRatePower`/`solarInvRatePower`/`solarInstallState` 0 as read on the aGate. The limits start at −1 (unlimited); a full-block `opt:1` write stores them with Debug Mode on and is acknowledged without storing otherwise. **Not enforced** (untested on the aGate); the fleet file's `utility`/`service` are what the emulator enforces. | site, config |
| 1703 → 1704 | per aPower: `batVol` (16 × the cell voltage), `gridVol1/2` and `inverterVolt1/2` (**single phase: two half-voltage legs**, 121.2 + 121.2 on a 242 V supply), equal leg currents, `middleBusVolt` 342.7, `gridFreq`, `DCDCStatus` 4/6/7 | site |
| 1705 → 1706 | per aPower: 16 `batVolt` cells (**integer mV on a flat LFP curve**, about 3,365 at full), `batTemp`, `batSoc`, `batSoh` 94.8, `currGrp` | site |
| 1833 → 1834, 1835 → 1836 | per aPower firmware/serials; `bmsState` 5/6/7, `ibgMainState` = programme (9 during a 17000 dispatch or an M704 force, #429, #436) | site |
| 1707 → 1708 ibg_run_status | programme (9 during an M704 force or a 17000 dispatch), `name` = the programme's name as in 1301 and 1726 ("" while it reads 9; measured in Self-Consumption and TOU, #431) and `electricity_type` 1 (**no `energyMode`** on this firmware), `dspRunstatus`, relays (`solarRelayStatus` = proximal PV relay, `pvRelay2` = remote1, `mainRelay1Status` and `gridRelay2` = grid relay, `mainRelay2Status` = genset relay, on every phase configuration (single phase too, so its presence doesn't tell the phases apart; not checked against an aGate), `blackStartRelay` 1, `smartRelay1–3`), `gridLineVol` (line V×10: on three phase line-to-line, √3 × line-to-neutral, modelled), `gridVol1/2` and `gridCurr1/2` (half-voltage legs on single phase), `gridFreq`, `dspSettingFreq`, `genVoltage`, `isTripPhs*En` | site |
| 1709 → 1710 relay_status | `gridRelayOpen` 1 when islanded; `genRelayOpen` 1 while a fitted generator is disconnected (0 with none, as on the reference site) | site protection, generator |
| 1723 → 1724 offgrid | read `offgridSet` (requested) / `offgridState` (actual) / `offgridSoc`. `offgridState` is 1 when islanded; on-grid it is 2 on V12R02B30D06 (app capture, 9 reads) and 0 on V12R02B60D00 profiles (not recorded on B60; 0 was read on V12R02B65D00 on 2026-12-03 and on 2026-10-15 with the firmware not recorded: plausible). Write `{opt:1, offgridSet, offgridSoc}` islands the site and sets the off-grid floor; its reply carries the block with `offgridState` 0, as in the B30D06 capture (#394). | `request_offgrid` |
| 1725 → 1726 mode_list | **answers only `opt:1`**; the reply has **no `reason`** (`current_id, result, opt, list`). Self 85232 / TOU 29287 / Backup 47522, `scheduling_type` 2/1/3, `electricity_type` 1, `reserved_soc` = site reserves (read-only: cloud-owned on real devices). The reference site's TOU programme is named by its owner ("Solar & Battery Plan"). | site |
| 1727 → 1728 mode set | **only `opt:3`**, `current_id` → native mode. Applies immediately and shows on Modbus 15507. | `set_native_mode` |
| 1403 → 1404 | `runingMode` (sic), `modeChoose` (the scheduling type here; the device read 14 under TOU, undecoded), `name` "" | site |
| 1405 → 1406 | the 9-field SoC block (`BBBackupSoc` 20). A full-block write applies `BBBackupSoc`; the eight min/max fields are inert and stay 0 (franklinwh-direct-connect-api catalogue 1405; plausible: its 2026-09-14 test has no raw record or firmware, #386). Partial writes get `reason:-2`. | — |
| 1407 → 1408 tou_schedule | The site's TOU schedule as `workdayLv/workdayTime/workdayFlag` and the same for `weekend` (block start times and tariff tiers, `waveType` 0 Off-Peak, 1 Mid-Peak, 2 On-Peak, 4 Super Off-Peak); gaps read as Off-Peak. One schedule for every day. `touStrategy` 1 (inferred). No TOU plan (`tou_schedule: []`, #368): `touStrategy` 0, `Lv` 0 and empty arrays (plausible, not verified). Writes are not emulated (`reason:4`); set the schedule with the control API's `tou` action. | site TOU schedule |
| 1409 → 1410 smart circuits | `SwXName/Mode/ProLoad/SocLowSet/...` from the site's circuits. Always three slots: on an AU aGate (two circuits) slot 3 is inert and default-populated (`Sw3Mode` 0, `Sw3SocLowSet` 20), as the reference aGate sent it (capture on V12R02B30D06, one site). A write (`opt:1`) switches the circuits, so their bound load really goes; schedules are acknowledged and discarded. | site circuits |
| 1411 → 1412 circuit meter | `Sw1Volt`/`Sw2Volt` (V×10), `SW1Curr/ExpPower/ExpEnergy` (circuit 1), `SW2*` (circuit 2), `CarSW*` (circuit 3 on North American models; 0 on AU, which has two circuits; the AU reference's 1412 has no `SW3` keys), `power/curr/volt/genpowerGen`, `freq` (Hz×10 integer), with the device's mixed `Sw`/`SW` casing | site circuits |
| 1901 → 1902 generator | The 1901 block (real key set and defaults from the reference aGate: `genEn` 0, `genStartElec` 20, `genCloseElec` 80, `startDelTime` 1800, `charge1` 11:00–23:59, exercise off) plus live `genStat` (0 off, 1 running, 2 cooldown, 3 fault) and `genpowerGen` (W). The trailing `power/curr/volt/freq` are gateway-level, as in 1412. A full-block write (`opt:1`) applies; partial frames get `reason:-2` (assumed, as for 1205/1405). `franklinwh_direct_connect_api.set_generator*` read-back verifies. V12R02B60D00 profiles add eight V2L keys (42 keys), with the values read there on 2026-11-26 (one site; spelling as read: `v2LModeEnable`, `v2LRunState`, `v2LCarRatedPower`, `v2LModeCtrl`, `v2LStartTimeout`, `v2lAccessMethod`, `v2lChargeEna`, `v2lOutVoltLevel`). Enable and run state as in 1302; `v2LCarRatedPower` is the V2L's `max_w` (5000 without V2L, as read) and `v2lChargeEna` its "Allow charging to aPower?" (plausible). A write that leaves them out keeps them, as measured; a write of them is not stored. | site generator |
| 1829 → 1830 deviceAlarms | `{num}`: the active-alarm count (the reference reads 0). The app's name, from the enum voidstarr/franklinwh_local recovered. The list shape when `num` > 0 is unknown. | site alarms |
| 1207, 1209, 1821, 1823, 1825 (unconfirmed) | Reads return the reference aGate's values: 1207 `enable 111, mode 222`, 1209 `enable 1`, 1821 `enable 0`, 1823 `powerOn 0, powerOff 0`, 1825 `power 0`. 1821–1825 are the app's **`debugMode` / `powerOn` / `chargeDevice`** (cloud cmdType 333), one-shot fields that ignore `id` on read: **treat writes as dangerous**. 1821 is Debug Mode: it reads `enable` 1 while on, and an `opt:1` write turns it on or off; while on, the battery stops (grid-connected), as on the reference aGate. Writes to 1209/1823/1825 are not emulated (`reason:4`); 1207 writes are stored with no effect. | — |
| 1903 → 1904 solar_pv | `solarPower` (deciwatts), `solarPowerGen` (kWh×10 today), `PV1RatedPower` (×100 W), `remoteSolarEn`, `solarRelayStat`, **`grid_feed_max` −1 unless the export limit is enforced** (then kW, unit unverified), `threePhPvEnb` | site |
| 1205 → 1206 der_comms | `sunsMdEn`, `ip`, `port` (the Modbus port), `enable`, `uri`, `dcap2030_5`, `lfdi`/`sfdi` (once registered), `pin`, `status2030_5`. A full-block write toggles Modbus (delayed) and the CSIP client; partial writes get `reason:-2`. | gateway + CSIP client |
| 1201 → 1202 | local `time`; `timezone` = the **standard** offset in hours (10 in Sydney all year; float for half-hour zones) with `DST` 0/1 as a separate flag; `timezoneStr` "" (the IANA name on the `spec` profile); `laitude` (sic) / `longitude` as **strings**, `postcode`, from the gateway's `location` ("" when unset) | site clock + location |
| 1109 → 1110 | Wi-Fi scan: `wifi_Info[{wifi_SSID, wifi_RSSI (%), wifi_Safety}]`, the aGate's own network and one placeholder neighbour; no `opt` key, as recorded. Answers at once (the aGate took 12–15 s) | — |
| 1111 → 1112 | Wi-Fi and access point: `wifi_SSID`, `wifi_Pw`, `ap_SSID`, `ap_Pw` (placeholders), `wifi_Safety`. `opt:1` stores the keys sent (library `set_wifi`); joining another network is not measured, so it is only stored | — |
| 1113 → 1114 | connectivity: router, internet and cloud up; the link `currentNetType` names connected if its switch (1119) is on | — |
| 1117 → 1118 | interfaces: `currentNetType` 3 (Wi-Fi), per interface DHCP, MAC, address, DNS, gateway (documentation addresses, locally administered MACs), the 4G operator's | — |
| 1119 → 1120 | network switches (read/write, stored) | — |
| 1251 → 1252 | a minimal compliance block (`IEEE_2030_5_EVAL`, …) | — |
| 1721 → 1722 device_control | read zeros. A full-block write with `reboot:1` **drops the socket, and both :502 and :9000 go down** for `reboot_s` (20 s), then come back. Site state persists. | `Gateway.reboot` |

**`opt` in replies.** Every reply echoes its request's `opt`: `opt:1` writes get `opt:1`, the
1727 mode set (`opt:3`) gets `opt:3`, reads get `opt:0`. Measured in an app capture of the
reference aGate (1409, 1723, 1725, 1727 and the reads; one site); applied to every cmdType here.

## Not covered

The [Compatibility Matrix](compatibility/direct-connect.md) lists every catalogued cmdType and
write with its status per firmware, generated from the code and the library's recordings (#415).


franklinwh-direct-connect-api's catalogue lists 70 read cmdTypes. **These 33 are not emulated**:
they answer `result:1, reason:4`, the aGate's reply for an unsupported cmdType. That reply here
means only that the emulator does not serve them, not that the aGate refuses them. The library's
baseline review of 2026-12-03 (library 0.7.0, emulator 4986f39) found the same list on both profiles; 1109, 1111, 1113 and 1117 have been served since (#393).

| cmdTypes | What the library records on the aGate (its catalogue and backlog, not re-measured here) |
|---|---|
| 1121 | cloud config |
| 1115 | installer/user config |
| 1103 | `reason:-2` without `devNum` in the request |
| 1123 | the aGate serial with `reason:-2` |
| 1203, 1211–1229, 1253–1277 | grid-compliance blocks (only 1251 is served, minimally) |
| 1401 | smart-circuit fields, writes refused with `-2` |
| 1501, 1503 | OTA status: idle `reason:5` and `reason:8` |
| 1801, 1827 | battery charge-inhibit thresholds; IBG DSP/main state |

A test, an add-on or a bridge that calls one of these is not verified by an emulator run.

## Recorded key sets

franklinwh-direct-connect-api 0.8.0 ships `data/keysets.json`: for each firmware and cmdType, the
reply keys, each key's kind (number, string, list, …) and the `opt`/`result`/`reason` codes the
reference aGate returned. `tests/test_dc_keysets.py` sends each recorded exchange to every aGate
profile and fails on a missing or extra key, a different kind or an unrecorded code (#402).

| Profile | Firmware | Recordings | Checked |
|---|---|---|---|
| `agate-v10r01b04d00` | V12R02B30D06_260304 | app capture, 2026-06-19 | 11 reads, the 1723 and 1727 writes |
| `agate-v12r02b60d00-candidate` | V12R02B60D00_260924 | live reads, 2026-10-31 and 2026-11-26 (derived from B30D06; no codes) | 11 reads |
| `agate-v12r02b65d00-candidate` | V12R02B65D00_261113 | read-only capture, 2026-12-03, one sample each | 23 reads |

Recorded but not checked: 1103, 1109, 1111, 1113, 1115, 1117, 1121, 1123, 1203, 1401, 1801 and
1827 (not served, above) and the 1409 write (it needs the whole smart-circuit block, which the
file holds as key names only). `agate-v12r02b65d00-candidate` runs V12R02B65D00 (#410); it becomes the default at
franklinwh-modbus 0.16.0. Its login and 1834 version values are from
the same capture (one sample). A match means the profile conforms to the library version's key sets for that firmware and
those recording dates, from one site; it says nothing about values.

## Error behaviour (as on the real aGate)

- 1725 with `opt` ≠ 1, and 1727 with `opt` ≠ 3: **no reply** (the client times out).
- Reads needing `id` (1703/1705/1833/1835) or `date` (1303) without it: `result:1,
  reason:-1` with the usual keys present but empty or zero (e.g. `devMap` is there, empty; only the echoed
  `id`, or 1303's `date` and `dayType`, are left out), so test the value, not the key's presence.
- Partial full-block writes (1205, 1405, 1721): `result:1, reason:-2`.
- Normal replies carry `opt`, `result: 0` and `reason: 0` (except 1726 and 1728, which have no
  `reason`).
- Other request cmdTypes (odd codes, 1101–1997) not implemented here: `result:1, reason:4`,
  with the socket kept open.
- Even codes are reply codes, not requests: no reply, the socket stays open (the client times
  out).
- Odd codes outside 1101–1997 (e.g. the cloud relay codes 203/211, 1099, 1999): **the connection is closed.**

## Connections

The aGate's Direct Connect client limit has not been measured, so by default the emulator
accepts any number of clients on :9000. To test client contention, opt in with
`quirks: {dc_max_connections: 1}`: the extra client is closed (or left hanging with
`busy_behaviour: hang`) and counted as refused in the Monitor, as on Modbus TCP.

## Faults

`gw.dc_faults` (or `ctl <gw> dc-fault …`) are separate from the Modbus faults and act the same
way: `latency_s`, `offline`, `session_held` (the next client is refused as if another holds the
session, per `busy_behaviour`), `drop_responses`, `reset_after` (close after N more requests),
`slow_p`/`slow_ms`, and `exception` (replies `result:1, reason:<n>`). `range_fault` is Modbus TCP
only (register ranges) and is refused here.

## Cross-protocol consistency

Both ports render one `Site`:

- `701.W` = `p_uti`, `714.DCW` = `p_fhp` (same sign), and `713.SoC` = `soc`×10.
- `1727` mode set → `15507`.
- `1723` off-grid → `701.ConnSt` 0 / `DERMode` grid-forming.
- An outage → `gridRelayOpen` 1 and `offgridState` 1 with `offgridSet` 0.
- `1205 sunsMdEn=0` → :502 closes.
- CSIP controls registered via `1205` act on power seen on both ports.

## Unknown or unverified

- The encoding of `status2030_5` (the emulator uses 0 disabled, 1 registering, 2 registered,
  3 comms-lost), and the types of `lfdi`/`sfdi` (strings here).
- The unit of `grid_feed_max` when a limit is applied (kW here, matching the cloud's
  `gridFeedMax`).
- `elecnet_state` (undecoded on real devices; 0 connected / 1 islanded here) and
  `offgridreason` values.
- Tier attribution (no tariff model: everything is booked to `flat`).
- Daily totals start when the emulator starts, not at a real midnight, on the first day.
