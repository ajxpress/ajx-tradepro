def test_login_and_me(client, two_orgs_with_owners):
    (org_a, owner_a), _ = two_orgs_with_owners
    r = client.post("/api/v1/auth/login", json={"email": owner_a.email, "password": "Password123!"})
    assert r.status_code == 200, r.text
    tok = r.json()["access_token"]

    r2 = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert r2.status_code == 200
    body = r2.json()
    assert body["email"] == owner_a.email
    assert body["organization_id"] == str(org_a.id)


def test_login_rejects_bad_password(client, two_orgs_with_owners):
    (_, owner_a), _ = two_orgs_with_owners
    # Use a password longer than 8 chars so it passes schema validation, but is still wrong
    r = client.post("/api/v1/auth/login", json={"email": owner_a.email, "password": "WrongPassword123!"})
    assert r.status_code == 401