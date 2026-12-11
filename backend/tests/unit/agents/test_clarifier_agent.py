def test_model_other_options_are_dropped_because_the_app_adds_its_own() -> None:
    """E14 bug 2: "Other" showed twice when the model listed one too."""
    from app.agents.clarifier_agent import tap_options

    assert tap_options(
        ["No injuries", " Other ", "Knee issues", "other (please say)", "Something else", "knee issues", ""]
    ) == [
        "No injuries",
        "Knee issues",
    ]
    assert tap_options(["Others", "Yes"]) == ["Yes"]  # then too few options: the question is skipped
