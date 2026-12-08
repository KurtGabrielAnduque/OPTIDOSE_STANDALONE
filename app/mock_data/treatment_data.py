# Equivalent of finalDataForPredictionPage (pass final_data_for_prediction_page[0] to show_prediction)
final_data_for_prediction_page = [
    {
        "id": 1,
        "sample_ref_number": "SMPL-0001",
        "raw_water_quality": {
            "turbidity": 200,
            "ph": 6.0,
            "conductivity": 100,
            "temperature": 25,
            "alkalinity": 40,
        },
        "recommendation": {
            "id": 1,
            "predicted_dosage": 28,
            "volume_to_dispense": 14,
            "concentration_configuration": {
                "id": 1,
                "stock_solution_volume_l": 1,
                "alum_mass_g": 2,
            },
        },
        "status": "prediction_complete",
        "analyzed_at": "2026-09-17T09:00:00",
    }
]

# Equivalent of initialValidationData (before any trials are run)
initial_validation_data = {
    "id": 1,
    "sample_ref_number": "SMPL-0001",
    "raw_water_quality": {
        "turbidity": 200,
        "ph": 6.0,
        "conductivity": 100,
        "temperature": 25,
        "alkalinity": 40,
    },
    "recommendation": {
        "id": 1,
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
        "treatment_procedure_configuration": {
            "id": 1,
            "name": "Maynilad Standard Validation Procedure",
            "version": "1.0",
            "flash_mix_rpm": 185,
            "flash_mix_duration": 8,
            "slow_mix_rpm": 30,
            "slow_mix_duration": 600,
            "settling_duration": 960,
        },
        "validation_trials": [],
        "final_validated_dosage": None,
        "overall_status": "in_progress",
        "validated_at": None,
    },
}

# Equivalent of validationResultData (with Trial 1 failed and Trial 2 passed)
validation_result_data = [
    {
        "id": 1,
        "sample_ref_number": "SMPL-0001",
        "raw_water_quality": {
            "turbidity": 200,
            "ph": 6.0,
            "conductivity": 100,
            "temperature": 25,
            "alkalinity": 40,
        },
        "recommendation": {
            "id": 1,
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
            "treatment_procedure_configuration": {
                "id": 1,
                "name": "Maynilad Standard Validation Procedure",
                "version": "1.0",
                "flash_mix_rpm": 185,
                "flash_mix_duration": 8,
                "slow_mix_rpm": 30,
                "slow_mix_duration": 600,
                "settling_duration": 960,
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
            "validated_at": "2026-09-17T09:45:00",
        },
    }
]