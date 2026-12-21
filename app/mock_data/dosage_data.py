


# this is the final payload that the system must receive after 
# performing the raw water analysis 

# the raw water quality parameters can be orginated from embedded system
# or it can orginated from manual input from the operator

dosage_recommendation_payload = {
    "id": 1,
    "analysis_request_id": "550e8400-e29b-41d4-a716-446655440000",
    "sample_ref_number": "SMPL-0001",
    "raw_water_quality": {
        "turbidity": 200.00,
        "ph": 6.00,
        "conductivity": 100.00,
        "temperature": 25.00,
        "alkalinity": 40.00, # predicted by the machine learning
        "flow_rate": 800, 
        # flow rate is zero if the service layer receive the water quality parameter from embedded system
        # flow rate must have value if the operator manually input it

    },

    #==========================
    # should I include here raw water analysis configuration?
    # "analysis_config": {
    #        "stirring_speed": 120,
    #        "stirring_duration": 60
    #    },
    #=========================

    "recommendation": { # name it to prediction instead of recommendation
        "id": 1,
        "predicted_treatment":"ALUMINA", # ALUMINA or PACL
        "predicted_dosage": 28.00,
        "volume_to_dispense": 14.00,
        "concentration_configuration": {
            "id": 1,
            "stock_solution_volume_l": 1.00,
            "alum_mass_g": 2.00,
        },
    },
    "status": "prediction_complete",
    "analyzed_at": "2026-09-17T09:00:00Z",
}
