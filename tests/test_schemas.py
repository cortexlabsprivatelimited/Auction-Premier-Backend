from app.schemas.teams import Team


def test_team_serializes_to_camel_case():
    team = Team(id="1", name="Warriors", total_points=1500, spent_points=300, created_at="2024-01-01T00:00:00Z")
    dumped = team.model_dump(by_alias=True)
    assert dumped["totalPoints"] == 1500
    assert dumped["spentPoints"] == 300
    assert "total_points" not in dumped


def test_team_parses_from_camel_case_payload():
    payload = {
        "id": "1",
        "name": "Warriors",
        "totalPoints": 1500,
        "spentPoints": 300,
        "createdAt": "2024-01-01T00:00:00Z",
    }
    team = Team.model_validate(payload)
    assert team.total_points == 1500
    assert team.created_at == "2024-01-01T00:00:00Z"
