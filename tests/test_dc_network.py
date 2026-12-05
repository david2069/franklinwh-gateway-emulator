"""#393: Direct Connect 1109, 1111, 1113 and 1117, driven by franklinwh-direct-connect-api's own
network module (0.10.0), and shared with the Cloud API's sendMqtt 335/337/339/341."""

import pytest
from conftest import make_gateway
from franklinwh_direct_connect_api.client import DirectConnectClient

from franklinwh_emulator import cloud_app, cloud_more

network = pytest.importorskip("franklinwh_direct_connect_api.network")


@pytest.fixture
def gw(clock):
    g = make_gateway(clock, seed=7, dc_port=0)
    g.start()
    yield g
    g.stop()


@pytest.fixture
def dc(gw):
    c = DirectConnectClient(*gw.dc_address, timeout=2, retries=0)
    c.transport.connect()
    c.login()
    yield c
    c.transport.close()


def test_network_state_reads_wifi_as_the_active_link(dc):
    st = network.network_state(dc)
    assert st["active"]["key"] == "wifi" and st["active"]["ip"].startswith("192.0.2.")
    assert "wifi" in st["linked_transports"]
    wifi = next(i for i in st["interfaces"] if i["key"] == "wifi")
    assert wifi["signal_pct"] == network.scan_wifi(dc)["networks"][0]["signal_pct"]


def test_scan_lists_the_stored_network_first(dc):
    found = network.scan_wifi(dc)
    assert (found["result"], found["networks"][0]["ssid"]) == (0, "emulator-wifi")
    assert all(0 <= n["signal_pct"] <= 100 for n in found["networks"])     # a percentage


def test_confirm_stored_network(dc):
    """The app's Confirm: re-send the stored network (measured on V12R02B65D00: result 0, link
    unchanged)."""
    r = network.switch_to_wifi(dc, "emulator-wifi", use_stored=True, timeout_s=5, poll_s=0.1)
    assert r["preflight"]["passed"] and r["write_ack"]["result"] == 0
    assert r["verification"]["state"] == "connected" and r["verification"]["after"]["ssid_matches"]
    assert dc.wifi_config()["wifi_SSID"] == "emulator-wifi"


def test_direct_connect_and_cloud_share_one_state(gw, dc):
    dc.call(1111, {"opt": 1, "wifi_SSID": "lab", "wifi_Pw": "secret", "ap_SSID": "x", "ap_Pw": "y"})
    assert cloud_app.wifi_settings(None, gw, {"opt": 0})["wifi_SSID"] == "lab"
    assert cloud_more.wifi_scan(None, gw, {})["wifi_Info"][0]["wifi_SSID"] == "lab"
    cloud_more.network_switches(None, gw, {"opt": 1, "wifiNetSwitch": 0})
    assert dc.network_switches()["wifiNetSwitch"] == 0
    assert dc.connectivity()["wifiConnectRouterStatus"] == 0
    assert cloud_more.network_status(None, gw, {})["wifiConnectRouterStatus"] == 0
