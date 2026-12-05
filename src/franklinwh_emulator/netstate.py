"""The aGate's network settings, one per gateway, shared by Direct Connect (1109 Wi-Fi scan, 1111
Wi-Fi and access point, 1113 connectivity, 1117 interfaces, 1119 switches) and the Cloud API's
sendMqtt (335, 337, 339, 317 paraType 6, 341), so both report the same state (#393).

The key sets are the library recordings' (franklinwh-direct-connect-api keysets.json). The values
are the emulator's: placeholder names and passwords, documentation addresses (192.0.2.x) and
locally administered MACs. ``wifi_RSSI`` is a percentage, as franklinwh-direct-connect-api's
network module and franklinwh-cloud record it.
"""

from __future__ import annotations

import hashlib

NET_ETH0, NET_ETH1, NET_WIFI, NET_4G = 1, 2, 3, 4   # currentNetType / connType (franklinwh-cloud)
WIFI_SIGNAL_PCT = 80                                # the stored network's signal (emulator's)


class NetworkState:
    def __init__(self, serial: str):
        self.serial = serial
        self.wifi = {"wifi_SSID": "emulator-wifi", "wifi_Pw": "emulator",
                     "ap_SSID": "aGate_" + serial[-4:], "ap_Pw": "emulator"}
        self.switches = {"ethernet0NetSwitch": 1, "ethernet1NetSwitch": 0,
                         "wifiNetSwitch": 1, "4GNetSwitch": 1}
        host = 10 + int(hashlib.sha256(serial.encode()).hexdigest(), 16) % 240
        self.interfaces = {"currentNetType": NET_WIFI, "wifiDHCP": 1, "wifiMAC": self.mac(1),
                           "wifiStaticIP": f"192.0.2.{host}", "wifiDNS": "192.0.2.1",
                           "wifiGateWay": "192.0.2.1"}
        for n, nic in ((2, "eth0"), (3, "eth1")):
            self.interfaces.update({f"{nic}DHCP": int(nic == "eth1"), f"{nic}MAC": self.mac(n),
                                    f"{nic}StaticIP": "0.0.0.0", f"{nic}DNS": "0.0.0.0",
                                    f"{nic}GateWay": "0.0.0.0"})
        self.interfaces.update({"operatorMAC": self.mac(4), "operatorDNS": "0.0.0.0",
                                "operatorRSSI": 20, "awsStatus": 1})

    def mac(self, n: int) -> str:
        h = hashlib.sha256(self.serial.encode()).hexdigest()
        return "AA:BB:CC:" + ":".join(h[i:i + 2].upper() for i in (0, 2)) + f":{n:02X}"

    def scan(self) -> list[dict]:
        """Networks in range: the aGate's own Wi-Fi and one placeholder neighbour."""
        return [{"wifi_SSID": self.wifi["wifi_SSID"], "wifi_RSSI": WIFI_SIGNAL_PCT, "wifi_Safety": 1},
                {"wifi_SSID": "emulator-neighbour", "wifi_RSSI": 35, "wifi_Safety": 1}]

    def status(self) -> dict:
        """The connection: the link the interfaces name, if its switch is on; router and cloud up."""
        kind, sw = int(self.interfaces["currentNetType"]), self.switches
        return {"routerStatus": 1, "netStatus": 1, "awsStatus": int(self.interfaces["awsStatus"]),
                "EthConnectRouterStatus": int(kind in (NET_ETH0, NET_ETH1) and bool(
                    sw["ethernet0NetSwitch"] or sw["ethernet1NetSwitch"])),
                "wifiConnectRouterStatus": int(kind == NET_WIFI and bool(sw["wifiNetSwitch"])),
                "4GConnectBSStatus": int(kind == NET_4G and bool(sw["4GNetSwitch"])),
                "WifiSignalStrength": WIFI_SIGNAL_PCT, "4GSignalStrength": 0, "currentNetType": kind}
