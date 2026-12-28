# I think its better if validation property that each trial
# must have a property of treatment_used its either ALUMINUM_SULFATE OR PACL based on adjusted
history_dashboard_data = [
    {
        "id": 1,
        "sample_ref_number": "SMPL-0001",
        "raw_water_quality": {
            "turbidity": 200,
            "ph": 7.46,
            "conductivity": 106,
            "temperature": 28.4,
            "alkalinity": 66,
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
            "volume_to_dispense": 14.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 1,
            "session_started_at" : "2026-12-01T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                { # add property about chemical used named: "applied_chemical" 
                    # this is applied for each trial
                    "id": 1,
                    "trial_no": 1,
                    "applied_dosage": 28,
                    "applied_volume": 14.0,
                    "resulting_water_quality": {
                        "turbidity": 15.2,
                        "pH": 7.31,
                        "conductivity": 109,
                        "temperature": 28.4,
                        "alkalinity": 54,
                    },
                    "status": "failed",
                },
                {
                    "id": 2,
                    "trial_no": 2,
                    "applied_dosage": 30,
                    "applied_volume": 15.0,
                    "resulting_water_quality": {
                        "turbidity": 1.2,
                        "pH": 7.08,
                        "conductivity": 108,
                        "temperature": 28.4,
                        "alkalinity": 55,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 30,
            "overall_status": "validated",
        },
    },
    {
        "id": 2,
        "sample_ref_number": "SMPL-0002",
        "raw_water_quality": {
            "turbidity": 150,
            "ph": 7.13,
            "conductivity": 107,
            "temperature": 24.6,
            "alkalinity": 64,
        },
        "recommendation": {
            "id": 2,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 24,
            "volume_to_dispense": 12.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 2,
            "session_started_at" : "2026-12-02T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 3,
                    "trial_no": 1,
                    "applied_dosage": 24,
                    "applied_volume": 12.0,
                    "resulting_water_quality": {
                        "turbidity": 2.35,
                        "pH": 6.85,
                        "conductivity": 107,
                        "temperature": 24.6,
                        "alkalinity": 54,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 24,
            "overall_status": "validated",
        },
    },
    {
        "id": 3,
        "sample_ref_number": "SMPL-0003",
        "raw_water_quality": {
            "turbidity": 350,
            "ph": 6.8,
            "conductivity": 266,
            "temperature": 28.2,
            "alkalinity": 88,
        },
        "recommendation": {
            "id": 3,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 42,
            "volume_to_dispense": 21.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 3,
            "session_started_at" : "2026-12-03T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 4,
                    "trial_no": 1,
                    "applied_dosage": 42,
                    "applied_volume": 21.0,
                    "resulting_water_quality": {
                        "turbidity": 8.4,
                        "pH": 6.65,
                        "conductivity": 274,
                        "temperature": 28.2,
                        "alkalinity": 86,
                    },
                    "status": "failed",
                },
                {
                    "id": 5,
                    "trial_no": 2,
                    "applied_dosage": 44,
                    "applied_volume": 22.0,
                    "resulting_water_quality": {
                        "turbidity": 5.8,
                        "pH": 6.41,
                        "conductivity": 271,
                        "temperature": 28.2,
                        "alkalinity": 80,
                    },
                    "status": "failed",
                },
                {
                    "id": 6,
                    "trial_no": 3,
                    "applied_dosage": 46,
                    "applied_volume": 23.0,
                    "resulting_water_quality": {
                        "turbidity": 2.1,
                        "pH": 6.6,
                        "conductivity": 270,
                        "temperature": 28.2,
                        "alkalinity": 83,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 46,
            "overall_status": "validated",
        },
    },
    {
        "id": 4,
        "sample_ref_number": "SMPL-0004",
        "raw_water_quality": {
            "turbidity": 80,
            "ph": 7.94,
            "conductivity": 186,
            "temperature": 24.6,
            "alkalinity": 83,
        },
        "recommendation": {
            "id": 4,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 16,
            "volume_to_dispense": 8.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 4,
            "session_started_at" : "2026-12-04T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 7,
                    "trial_no": 1,
                    "applied_dosage": 16,
                    "applied_volume": 8.0,
                    "resulting_water_quality": {
                        "turbidity": 1.8,
                        "pH": 7.85,
                        "conductivity": 197,
                        "temperature": 24.6,
                        "alkalinity": 72,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 16,
            "overall_status": "validated",
        },
    },
    {
        "id": 5,
        "sample_ref_number": "SMPL-0005",
        "raw_water_quality": {
            "turbidity": 500,
            "ph": 6.9,
            "conductivity": 111,
            "temperature": 28.4,
            "alkalinity": 50,
        },
        "recommendation": {
            "id": 5,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 58,
            "volume_to_dispense": 29.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 5,
            "session_started_at" : "2026-12-05T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 8,
                    "trial_no": 1,
                    "applied_dosage": 58,
                    "applied_volume": 29.0,
                    "resulting_water_quality": {
                        "turbidity": 12.6,
                        "pH": 6.41,
                        "conductivity": 123,
                        "temperature": 28.4,
                        "alkalinity": 47,
                    },
                    "status": "failed",
                },
                {
                    "id": 9,
                    "trial_no": 2,
                    "applied_dosage": 60,
                    "applied_volume": 30.0,
                    "resulting_water_quality": {
                        "turbidity": 6.2,
                        "pH": 6.6,
                        "conductivity": 122,
                        "temperature": 28.4,
                        "alkalinity": 39,
                    },
                    "status": "failed",
                },
                {
                    "id": 10,
                    "trial_no": 3,
                    "applied_dosage": 62,
                    "applied_volume": 31.0,
                    "resulting_water_quality": {
                        "turbidity": 3.4,
                        "pH": 6.76,
                        "conductivity": 113,
                        "temperature": 28.4,
                        "alkalinity": 48,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 62,
            "overall_status": "validated",
        },
    },
    {
        "id": 6,
        "sample_ref_number": "SMPL-0006",
        "raw_water_quality": {
            "turbidity": 120,
            "ph": 7.49,
            "conductivity": 297,
            "temperature": 25.7,
            "alkalinity": 45,
        },
        "recommendation": {
            "id": 6,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 20,
            "volume_to_dispense": 10.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 6,
            "session_started_at" : "2026-12-06T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 11,
                    "trial_no": 1,
                    "applied_dosage": 20,
                    "applied_volume": 10.0,
                    "resulting_water_quality": {
                        "turbidity": 4.2,
                        "pH": 7.06,
                        "conductivity": 300,
                        "temperature": 25.7,
                        "alkalinity": 37,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 20,
            "overall_status": "validated",
        },
    },
    {
        "id": 7,
        "sample_ref_number": "SMPL-0007",
        "raw_water_quality": {
            "turbidity": 275,
            "ph": 6.92,
            "conductivity": 262,
            "temperature": 29.0,
            "alkalinity": 55,
        },
        "recommendation": {
            "id": 7,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 36,
            "volume_to_dispense": 18.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 7,
            "session_started_at" : "2026-12-07T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 12,
                    "trial_no": 1,
                    "applied_dosage": 36,
                    "applied_volume": 18.0,
                    "resulting_water_quality": {
                        "turbidity": 6.8,
                        "pH": 6.7,
                        "conductivity": 268,
                        "temperature": 29.0,
                        "alkalinity": 43,
                    },
                    "status": "failed",
                },
                {
                    "id": 13,
                    "trial_no": 2,
                    "applied_dosage": 34,
                    "applied_volume": 17.0,
                    "resulting_water_quality": {
                        "turbidity": 2.8,
                        "pH": 6.75,
                        "conductivity": 264,
                        "temperature": 29.0,
                        "alkalinity": 44,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 34,
            "overall_status": "validated",
        },
    },
    {
        "id": 8,
        "sample_ref_number": "SMPL-0008",
        "raw_water_quality": {
            "turbidity": 45,
            "ph": 7.45,
            "conductivity": 236,
            "temperature": 28.4,
            "alkalinity": 55,
        },
        "recommendation": {
            "id": 8,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 12,
            "volume_to_dispense": 6.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 8,
            "session_started_at" : "2026-12-08T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 14,
                    "trial_no": 1,
                    "applied_dosage": 12,
                    "applied_volume": 6.0,
                    "resulting_water_quality": {
                        "turbidity": 0.85,
                        "pH": 7.19,
                        "conductivity": 244,
                        "temperature": 28.4,
                        "alkalinity": 43,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 12,
            "overall_status": "validated",
        },
    },
    {
        "id": 9,
        "sample_ref_number": "SMPL-0009",
        "raw_water_quality": {
            "turbidity": 800,
            "ph": 7.53,
            "conductivity": 156,
            "temperature": 28.1,
            "alkalinity": 42,
        },
        "recommendation": {
            "id": 9,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 78,
            "volume_to_dispense": 39.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 9,
            "session_started_at" : "2026-12-09T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 15,
                    "trial_no": 1,
                    "applied_dosage": 78,
                    "applied_volume": 39.0,
                    "resulting_water_quality": {
                        "turbidity": 25.4,
                        "pH": 7.38,
                        "conductivity": 157,
                        "temperature": 28.1,
                        "alkalinity": 35,
                    },
                    "status": "failed",
                },
                {
                    "id": 16,
                    "trial_no": 2,
                    "applied_dosage": 80,
                    "applied_volume": 40.0,
                    "resulting_water_quality": {
                        "turbidity": 18.2,
                        "pH": 7.3,
                        "conductivity": 158,
                        "temperature": 28.1,
                        "alkalinity": 37,
                    },
                    "status": "failed",
                },
                {
                    "id": 17,
                    "trial_no": 3,
                    "applied_dosage": 82,
                    "applied_volume": 41.0,
                    "resulting_water_quality": {
                        "turbidity": 9.5,
                        "pH": 7.07,
                        "conductivity": 166,
                        "temperature": 28.1,
                        "alkalinity": 37,
                    },
                    "status": "failed",
                },
            ],
            "final_validated_dosage": None,
            "overall_status": "not_validated",
        },
    },
    {
        "id": 10,
        "sample_ref_number": "SMPL-0010",
        "raw_water_quality": {
            "turbidity": 180,
            "ph": 7.48,
            "conductivity": 201,
            "temperature": 29.3,
            "alkalinity": 93,
        },
        "recommendation": {
            "id": 10,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 26,
            "volume_to_dispense": 13.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 10,
            "session_started_at" : "2026-12-10T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 18,
                    "trial_no": 1,
                    "applied_dosage": 26,
                    "applied_volume": 13.0,
                    "resulting_water_quality": {
                        "turbidity": 5.0,
                        "pH": 7.37,
                        "conductivity": 205,
                        "temperature": 29.3,
                        "alkalinity": 88,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 26,
            "overall_status": "validated",
        },
    },
    {
        "id": 11,
        "sample_ref_number": "SMPL-0011",
        "raw_water_quality": {
            "turbidity": 320,
            "ph": 7.62,
            "conductivity": 237,
            "temperature": 25.6,
            "alkalinity": 89,
        },
        "recommendation": {
            "id": 11,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 40,
            "volume_to_dispense": 20.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 11,
            "session_started_at" : "2026-12-11T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 19,
                    "trial_no": 1,
                    "applied_dosage": 40,
                    "applied_volume": 20.0,
                    "resulting_water_quality": {
                        "turbidity": 5.01,
                        "pH": 7.17,
                        "conductivity": 249,
                        "temperature": 25.6,
                        "alkalinity": 82,
                    },
                    "status": "failed",
                },
                {
                    "id": 20,
                    "trial_no": 2,
                    "applied_dosage": 42,
                    "applied_volume": 21.0,
                    "resulting_water_quality": {
                        "turbidity": 3.2,
                        "pH": 7.47,
                        "conductivity": 241,
                        "temperature": 25.6,
                        "alkalinity": 79,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 42,
            "overall_status": "validated",
        },
    },
    {
        "id": 12,
        "sample_ref_number": "SMPL-0012",
        "raw_water_quality": {
            "turbidity": 95,
            "ph": 7.24,
            "conductivity": 293,
            "temperature": 24.3,
            "alkalinity": 49,
        },
        "recommendation": {
            "id": 12,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 18,
            "volume_to_dispense": 9.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 12,
            "session_started_at" : "2026-12-12T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 21,
                    "trial_no": 1,
                    "applied_dosage": 18,
                    "applied_volume": 9.0,
                    "resulting_water_quality": {
                        "turbidity": 3.15,
                        "pH": 7.12,
                        "conductivity": 298,
                        "temperature": 24.3,
                        "alkalinity": 37,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 18,
            "overall_status": "validated",
        },
    },
    {
        "id": 13,
        "sample_ref_number": "SMPL-0013",
        "raw_water_quality": {
            "turbidity": 650,
            "ph": 7.13,
            "conductivity": 116,
            "temperature": 26.3,
            "alkalinity": 94,
        },
        "recommendation": {
            "id": 13,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 70,
            "volume_to_dispense": 35.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 13,
            "session_started_at" : "2026-12-13T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 22,
                    "trial_no": 1,
                    "applied_dosage": 70,
                    "applied_volume": 35.0,
                    "resulting_water_quality": {
                        "turbidity": 18.5,
                        "pH": 6.84,
                        "conductivity": 116,
                        "temperature": 26.3,
                        "alkalinity": 82,
                    },
                    "status": "failed",
                },
                {
                    "id": 23,
                    "trial_no": 2,
                    "applied_dosage": 72,
                    "applied_volume": 36.0,
                    "resulting_water_quality": {
                        "turbidity": 8.2,
                        "pH": 6.76,
                        "conductivity": 124,
                        "temperature": 26.3,
                        "alkalinity": 82,
                    },
                    "status": "failed",
                },
                {
                    "id": 24,
                    "trial_no": 3,
                    "applied_dosage": 74,
                    "applied_volume": 37.0,
                    "resulting_water_quality": {
                        "turbidity": 4.6,
                        "pH": 6.93,
                        "conductivity": 125,
                        "temperature": 26.3,
                        "alkalinity": 86,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 74,
            "overall_status": "validated",
        },
    },
    {
        "id": 14,
        "sample_ref_number": "SMPL-0014",
        "raw_water_quality": {
            "turbidity": 230,
            "ph": 6.74,
            "conductivity": 100,
            "temperature": 29.7,
            "alkalinity": 68,
        },
        "recommendation": {
            "id": 14,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 32,
            "volume_to_dispense": 16.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 14,
            "session_started_at" : "2026-12-14T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 25,
                    "trial_no": 1,
                    "applied_dosage": 32,
                    "applied_volume": 16.0,
                    "resulting_water_quality": {
                        "turbidity": 2.6,
                        "pH": 6.25,
                        "conductivity": 105,
                        "temperature": 29.7,
                        "alkalinity": 58,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 32,
            "overall_status": "validated",
        },
    },
    {
        "id": 15,
        "sample_ref_number": "SMPL-0015",
        "raw_water_quality": {
            "turbidity": 400,
            "ph": 7.87,
            "conductivity": 322,
            "temperature": 27.8,
            "alkalinity": 99,
        },
        "recommendation": {
            "id": 15,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 48,
            "volume_to_dispense": 24.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 15,
            "session_started_at" : "2026-12-15T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 26,
                    "trial_no": 1,
                    "applied_dosage": 48,
                    "applied_volume": 24.0,
                    "resulting_water_quality": {
                        "turbidity": 4.75,
                        "pH": 7.55,
                        "conductivity": 326,
                        "temperature": 27.8,
                        "alkalinity": 92,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 48,
            "overall_status": "validated",
        },
    },
    {
        "id": 16,
        "sample_ref_number": "SMPL-0016",
        "raw_water_quality": {
            "turbidity": 60,
            "ph": 7.64,
            "conductivity": 238,
            "temperature": 29.7,
            "alkalinity": 35,
        },
        "recommendation": {
            "id": 16,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 14,
            "volume_to_dispense": 7.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 16,
            "session_started_at" : "2026-12-16T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 27,
                    "trial_no": 1,
                    "applied_dosage": 14,
                    "applied_volume": 7.0,
                    "resulting_water_quality": {
                        "turbidity": 1.45,
                        "pH": 7.32,
                        "conductivity": 253,
                        "temperature": 29.7,
                        "alkalinity": 33,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 14,
            "overall_status": "validated",
        },
    },
    {
        "id": 17,
        "sample_ref_number": "SMPL-0017",
        "raw_water_quality": {
            "turbidity": 550,
            "ph": 6.67,
            "conductivity": 192,
            "temperature": 29.3,
            "alkalinity": 74,
        },
        "recommendation": {
            "id": 17,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 64,
            "volume_to_dispense": 32.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 17,
            "session_started_at" : "2026-12-17T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 28,
                    "trial_no": 1,
                    "applied_dosage": 64,
                    "applied_volume": 32.0,
                    "resulting_water_quality": {
                        "turbidity": 7.8,
                        "pH": 6.51,
                        "conductivity": 199,
                        "temperature": 29.3,
                        "alkalinity": 63,
                    },
                    "status": "failed",
                },
                {
                    "id": 29,
                    "trial_no": 2,
                    "applied_dosage": 62,
                    "applied_volume": 31.0,
                    "resulting_water_quality": {
                        "turbidity": 3.5,
                        "pH": 6.19,
                        "conductivity": 194,
                        "temperature": 29.3,
                        "alkalinity": 65,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 62,
            "overall_status": "validated",
        },
    },
    {
        "id": 18,
        "sample_ref_number": "SMPL-0018",
        "raw_water_quality": {
            "turbidity": 175,
            "ph": 7.72,
            "conductivity": 350,
            "temperature": 28.6,
            "alkalinity": 51,
        },
        "recommendation": {
            "id": 18,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 25,
            "volume_to_dispense": 12.5,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 18,
            "session_started_at" : "2026-12-18T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 30,
                    "trial_no": 1,
                    "applied_dosage": 25,
                    "applied_volume": 12.5,
                    "resulting_water_quality": {
                        "turbidity": 2.85,
                        "pH": 7.61,
                        "conductivity": 365,
                        "temperature": 28.6,
                        "alkalinity": 41,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 25,
            "overall_status": "validated",
        },
    },
    {
        "id": 19,
        "sample_ref_number": "SMPL-0019",
        "raw_water_quality": {
            "turbidity": 950,
            "ph": 6.75,
            "conductivity": 235,
            "temperature": 29.2,
            "alkalinity": 89,
        },
        "recommendation": {
            "id": 19,
            "predicted_treatment":"ALUMINUM_SULFATE", # or PACL
            "predicted_dosage": 90,
            "volume_to_dispense": 45.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 19,
            "session_started_at" : "2026-12-01T19:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 31,
                    "trial_no": 1,
                    "applied_dosage": 90,
                    "applied_volume": 45.0,
                    "resulting_water_quality": {
                        "turbidity": 32.5,
                        "pH": 6.27,
                        "conductivity": 241,
                        "temperature": 29.2,
                        "alkalinity": 83,
                    },
                    "status": "failed",
                },
                {
                    "id": 32,
                    "trial_no": 2,
                    "applied_dosage": 94,
                    "applied_volume": 47.0,
                    "resulting_water_quality": {
                        "turbidity": 15.8,
                        "pH": 6.52,
                        "conductivity": 246,
                        "temperature": 29.2,
                        "alkalinity": 80,
                    },
                    "status": "failed",
                },
                {
                    "id": 33,
                    "trial_no": 3,
                    "applied_dosage": 98,
                    "applied_volume": 49.0,
                    "resulting_water_quality": {
                        "turbidity": 7.2,
                        "pH": 6.3,
                        "conductivity": 249,
                        "temperature": 29.2,
                        "alkalinity": 86,
                    },
                    "status": "failed",
                },
            ],
            "final_validated_dosage": None,
            "overall_status": "not_validated",
        },
    },
    {
        "id": 20,
        "sample_ref_number": "SMPL-0020",
        "raw_water_quality": {
            "turbidity": 310,
            "ph": 6.87,
            "conductivity": 116,
            "temperature": 26.0,
            "alkalinity": 64,
        },
        "recommendation": {
            "id": 20,
            "predicted_treatment":"PACL", # or PACL
            "predicted_dosage": 38,
            "volume_to_dispense": 19.0,
            "concentration_configuration": {
                "id": 1,
                "sample_volume": 1,
                "stock_concentration": 2,
            },
        },
        "validation": {
            "id": 20,
            "session_started_at" : "2026-12-20T09:45:00",
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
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
                    "id": 34,
                    "trial_no": 1,
                    "applied_dosage": 38,
                    "applied_volume": 19.0,
                    "resulting_water_quality": {
                        "turbidity": 3.9,
                        "pH": 6.56,
                        "conductivity": 116,
                        "temperature": 26.0,
                        "alkalinity": 61,
                    },
                    "status": "passed",
                },
            ],
            "final_validated_dosage": 38,
            "overall_status": "validated",
        },
    },
]
