# Equivalent of finalDataForPredictionPage (pass final_data_for_prediction_page[0] to show_prediction)
final_data_for_prediction_page = [
    {
        "id": 1,
        "sample_ref_number": "SMPL-0001",
        "analyzed_at": "2026-09-17T01:00:00Z",
        "raw_water_quality": {
            "turbidity": 200,
            "ph": 6.0,
            "conductivity": 100,
            "temperature": 25,
            "alkalinity": 40,
        },
        #==========================
        # should I include here raw water analysis configuration?
        # "analysis_config": {
        #        "stirring_speed": 120,
        #        "stirring_duration": 60
        #    },
        #=========================
        "recommendation": {
            "id": 1,
            "predicted_treatment":"ALUMINUM_SULFATE", # ALUMINUM_SULFATE or PACL
            "predicted_dosage": 28,
            "volume_to_dispense": 14,
            "concentration_configuration": {
                "id": 1,
                "stock_solution_volume_l": 1,
                "alum_mass_g": 2,
            },
        },
        "status": "prediction_complete",
    }
]

# Equivalent of initialValidationData (before any trials are run)
initial_validation_data = [
    {
        "id": 1,
        "sample_ref_number": "SMPL-0001",
        "analyzed_at": "2026-09-17T01:00:00Z",
        "raw_water_quality": {
            "turbidity": 200,
            "ph": 6.0,
            "conductivity": 100,
            "temperature": 25,
            "alkalinity": 40,
        },
        #==========================
        # should I include here raw water analysis configuration?
        # "analysis_config": {
        #        "stirring_speed": 120,
        #        "stirring_duration": 60
        #    },
        #=========================
        "recommendation": {
            "id": 1,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 28,
            "volume_to_dispense": 14,
            "concentration_configuration": {
                "id": 1,
                "stock_solution_volume_l": 1,
                "alum_mass_g": 2,
            },
        },
        "validation": {
            "id": 1,
            "session_started_at" : None,
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Kurt Gabriel Anduque",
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
            },
            "validation_trials": [],
            "final_validated_dosage": None,
            "overall_status": "in_progress",
        },
    }
]

# Equivalent of validationResultData (with Trial 1 failed and Trial 2 passed)
validation_result_data = [
    {
        "id": 1,
        "sample_ref_number": "SMPL-0001",
        "analyzed_at": "2026-09-17T01:00:00Z",
        "raw_water_quality": {
            "turbidity": 200,
            "ph": 6.0,
            "conductivity": 100,
            "temperature": 25,
            "alkalinity": 40,
        },
        #==========================
        # should I include here raw water analysis configuration?
        # "analysis_config": {
        #        "stirring_speed": 120,
        #        "stirring_duration": 60
        #    },
        #=========================
        "recommendation": {
            "id": 1,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 28,
            "volume_to_dispense": 14,
            "concentration_configuration": {
                "id": 1,
                "stock_solution_volume_l": 1,
                "alum_mass_g": 2,
            },
        },
        "validation": {
            "id": 1,
            "session_started_at": "2026-09-17T01:45:00Z",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Kurt Gabriel Anduque",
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
            },
            "validation_trials": [
                {
                    "id": 1,
                    "trial_no": 1,
                    "applied_dosage": 28,
                    "applied_volume": 14,
                    "resulting_water_quality": {
                        "turbidity": 15.20,
                        "ph": 6.0,
                        "conductivity": 100,
                        "temperature": 25,
                        "alkalinity": 38,
                    },
                    "status": "failed",
                },
                {
                    "id": 2,
                    "trial_no": 2,
                    "applied_dosage": 30,
                    "applied_volume": 15,
                    "resulting_water_quality": {
                        "turbidity": 1.20,
                        "ph": 5.9,
                        "conductivity": 105,
                        "temperature": 25,
                        "alkalinity": 35,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 30,
            "overall_status": "validated",
        },
    }
]