def test_plugin_registered(pytestconfig) -> None:
    assert pytestconfig.pluginmanager.hasplugin("verigate")
