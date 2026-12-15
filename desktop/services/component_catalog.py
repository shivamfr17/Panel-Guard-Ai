"""Canonical component taxonomy for the Panel Guard AI detection dataset.

Class names are stable identifiers. A class is only detectable after training/evaluation
with representative labelled images; this catalog does not itself provide a trained model.
"""

COMPONENT_CLASSES = [
    "mcb", "mccb", "rcbo", "rcd", "isolator", "fuse_holder", "fuse",
    "motor_protection_breaker", "surge_protection_device", "changeover_switch",
    "contactor", "thermal_overload_relay", "control_relay", "interface_relay",
    "timer_relay", "safety_relay", "soft_starter", "variable_frequency_drive",
    "motor_starter", "plc", "plc_io_module", "switch_mode_power_supply",
    "control_transformer", "hmi", "terminal_block", "pe_terminal_block",
    "neutral_terminal_block", "distribution_block", "busbar", "din_rail",
    "wire", "cut_wire", "damaged_wire", "exposed_conductor", "burn_mark", "wire_marker", "cable_duct", "cable_gland", "cable_connector",
    "earth_bar", "push_button", "emergency_stop", "selector_switch",
    "pilot_indicator_lamp", "panel_meter", "current_transformer",
    "cabinet_fan", "cabinet_thermostat", "cabinet_heater", "door_interlock",
    "unknown_component",
]

CLASS_ID = {name: index for index, name in enumerate(COMPONENT_CLASSES)}

DISPLAY_NAMES = {
    "mcb": "Miniature circuit breaker (MCB)",
    "mccb": "Moulded-case circuit breaker (MCCB)",
    "rcbo": "Residual-current breaker with overcurrent protection (RCBO)",
    "rcd": "Residual-current device (RCD/RCCB)",
    "isolator": "Isolator / disconnector",
    "fuse_holder": "Fuse holder",
    "fuse": "Fuse",
    "motor_protection_breaker": "Motor protection circuit breaker",
    "surge_protection_device": "Surge protection device (SPD)",
    "changeover_switch": "Changeover switch",
    "contactor": "Contactor",
    "thermal_overload_relay": "Thermal overload relay",
    "control_relay": "Control relay",
    "interface_relay": "Interface relay",
    "timer_relay": "Timer relay",
    "safety_relay": "Safety relay",
    "soft_starter": "Soft starter",
    "variable_frequency_drive": "Variable-frequency drive (VFD)",
    "motor_starter": "Motor starter",
    "plc": "Programmable logic controller (PLC)",
    "plc_io_module": "PLC I/O module",
    "switch_mode_power_supply": "Switch-mode power supply",
    "control_transformer": "Control transformer",
    "hmi": "Human-machine interface (HMI)",
    "terminal_block": "Terminal block",
    "pe_terminal_block": "Protective-earth terminal block",
    "neutral_terminal_block": "Neutral terminal block",
    "distribution_block": "Power distribution block",
    "busbar": "Busbar",
    "din_rail": "DIN rail",
    "wire": "Wire / conductor",
    "cut_wire": "Cut / severed wire (visual review required)",
    "damaged_wire": "Damaged wire insulation (visual review required)",
    "exposed_conductor": "Exposed conductor (visual review required)",
    "burn_mark": "Possible heat / burn mark (visual review required)",
    "wire_marker": "Wire marker / ferrule label",
    "cable_duct": "Wiring duct / cable trunking",
    "cable_gland": "Cable gland",
    "cable_connector": "Cable connector",
    "earth_bar": "Protective-earth bar",
    "push_button": "Push button",
    "emergency_stop": "Emergency-stop button",
    "selector_switch": "Selector switch",
    "pilot_indicator_lamp": "Pilot / indicator lamp",
    "panel_meter": "Panel meter",
    "current_transformer": "Current transformer (CT)",
    "cabinet_fan": "Cabinet fan",
    "cabinet_thermostat": "Cabinet thermostat",
    "cabinet_heater": "Cabinet heater",
    "door_interlock": "Door interlock",
    "unknown_component": "Unknown component (manual identification required)",
}

REVIEW_SENSITIVE_CLASSES = {
    "mcb", "rcbo", "rcd", "isolator", "fuse_holder",
    "contactor", "control_relay", "interface_relay",
    "terminal_block", "pe_terminal_block", "neutral_terminal_block",
    "plc", "plc_io_module", "switch_mode_power_supply", "cut_wire", "damaged_wire",
    "exposed_conductor", "burn_mark", "unknown_component",
}
