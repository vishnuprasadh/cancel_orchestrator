from scripts.seed_data import validate_dataset, to_items


def test_dataset_has_expected_counts():
    result = validate_dataset()
    assert result["customers"] == 20000
    assert result["subscriptions"] == 20000
    assert result["benefit_usage_records"] == 20000
    assert result["cancellation_reasons"] == 4
    assert result["plan_distribution"] == {"BASIC": 7000, "PREMIUM": 7000, "ULTRA": 6000}


def test_non_applicable_benefits_are_omitted_from_dynamodb_usage_map():
    _, subscriptions, usage, _, _ = to_items()
    plans_by_customer = {s["customer_id"]: s["plan_id"] for s in subscriptions}
    expected = {
        "BASIC": {"shipping"},
        "PREMIUM": {"shipping", "video", "health"},
        "ULTRA": {"shipping", "video", "health", "audio", "ebooks", "photo"},
    }
    for item in usage:
        assert set(item["usage_counts"]) == expected[plans_by_customer[item["customer_id"]]]


def test_updated_health_policy_marks_two_for_partial_refund():
    from scripts.seed_data import read_json

    policy = read_json("refund_policy.json")
    health = policy["benefit_rules"]["health"]

    assert health["no_refund_if_usage_gt"] == 2
    assert health["partial_refund_min_inclusive"] == 1
    assert health["partial_refund_max_inclusive"] == 2
    assert "manual_review_exact_usage" not in health


def test_each_applicable_plan_benefit_has_full_zero_to_fifty_spread():
    import csv
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    with (root / "data" / "subscriptions.csv").open(newline="", encoding="utf-8") as f:
        subs = {r["customer_id"]: r["plan_id"] for r in csv.DictReader(f)}
    with (root / "data" / "benefit_usage.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    cols = {
        "shipping": "shipping_completed_count",
        "video": "video_watched_count",
        "health": "health_consultation_count",
        "audio": "audio_listened_count",
        "ebooks": "ebooks_read_count",
        "photo": "photos_stored_count",
    }
    benefits = {
        "BASIC": {"shipping"},
        "PREMIUM": {"shipping", "video", "health"},
        "ULTRA": {"shipping", "video", "health", "audio", "ebooks", "photo"},
    }
    for plan, applicable in benefits.items():
        for benefit in applicable:
            values = {
                int(r[cols[benefit]])
                for r in rows
                if subs[r["customer_id"]] == plan
            }
            assert values == set(range(51))

