from copy import deepcopy

# payload to be send when getting data from the database
create_settings_payload = {
    "name": "Kurt Gabriel Anduque",

    "analysis_config": {
        "stirring_speed": 120,
        "stirring_duration": 60
    },

    "coagulation_config": {
        "flash_mixing_speed": 185,
        "flash_mixing_duration": 8,
        "coagulant_dispense_timing": 5,

        "slow_mixing_configurations": [
            {
                "sequence_no": 1,
                "rpm": 85,
                "duration": 100
            },
            {
                "sequence_no": 2,
                "rpm": 45,
                "duration": 60
            },
            {
                "sequence_no": 3,
                "rpm": 30,
                "duration": 120
            }
        ],

        "settling_duration": 960
    },

    "concentration_config": {
        "stock_solution_volume_l": 1.0, # volume of distilled water used in creating the stock solution
        "alum_mass_g": 2.0 # amount of aluminum sulfate mixed in sample volume
    },
}


# payload when receiving payload from the service layer

settings_payload = {
    "id": 1,
    **deepcopy(create_settings_payload),
    "is_active": True,
    "created_at": "2026-11-19T10:15:59.009215Z"
}



