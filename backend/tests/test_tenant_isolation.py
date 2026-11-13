def test_branch_list_isolated_per_org(client, two_orgs_with_owners):
    (_, owner_a), (_, owner_b) = two_orgs_with_owners

    def login(email):
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
        return r.json()["access_token"]

    tok_a = login(owner_a.email)
    tok_b = login(owner_b.email)

    r = client.post(
        "/api/v1/branches",
        json={"name": "A-Shop", "code": "SHOP-A", "is_warehouse": False},
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert r.status_code == 201, r.text

    branches_a = client.get("/api/v1/branches", headers={"Authorization": f"Bearer {tok_a}"}).json()
    branches_b = client.get("/api/v1/branches", headers={"Authorization": f"Bearer {tok_b}"}).json()

    codes_a = {b["code"] for b in branches_a}
    codes_b = {b["code"] for b in branches_b}

    assert "SHOP-A" in codes_a
    assert "SHOP-A" not in codes_b