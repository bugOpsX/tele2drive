from fastapi.testclient import TestClient


def test_full_auth_settings_and_audit_lifecycle(auth_client: TestClient) -> None:
    # 1. Uninitialized state
    status_res = auth_client.get("/api/v1/auth/status")
    assert status_res.status_code == 200
    assert status_res.json()["initialized"] is False
    assert status_res.json()["authenticated"] is False

    # 2. Protected endpoints reject unauthenticated callers
    assert auth_client.get("/api/v1/auth/me").status_code == 401
    assert auth_client.get("/api/v1/settings").status_code == 401
    assert auth_client.get("/api/v1/audit-logs").status_code == 401

    # 3. Weak password rejected by validation
    weak_res = auth_client.post(
        "/api/v1/auth/setup",
        json={"email": "owner@example.com", "password": "short"},
    )
    assert weak_res.status_code == 422

    # 4. Initial owner setup succeeds and sets HttpOnly session cookie
    setup_res = auth_client.post(
        "/api/v1/auth/setup",
        json={"email": "owner@example.com", "password": "StrongPassword!123"},
    )
    assert setup_res.status_code == 201
    csrf = setup_res.json()["csrf_token"]
    assert setup_res.json()["user"]["email"] == "owner@example.com"
    assert "tdrive_session" in auth_client.cookies

    # 5. Second setup attempt is locked out (409 Conflict)
    second_setup = auth_client.post(
        "/api/v1/auth/setup",
        json={"email": "attacker@example.com", "password": "AnotherStrongPassword!1"},
    )
    assert second_setup.status_code == 409

    # 6. Authenticated /me and /settings work
    me_res = auth_client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["role"] == "owner"

    settings_res = auth_client.get("/api/v1/settings")
    assert settings_res.status_code == 200
    assert settings_res.json()["preferred_chunk_bytes"] == 512 * 1024 * 1024

    # 7. Mutating settings without CSRF fails (403)
    bad_csrf = auth_client.patch(
        "/api/v1/settings",
        json={"max_concurrent_transfers": 3},
    )
    assert bad_csrf.status_code == 403

    # 8. Mutating settings with valid CSRF succeeds
    ok_patch = auth_client.patch(
        "/api/v1/settings",
        json={"max_concurrent_transfers": 3, "theme_preference": "dark"},
        headers={"X-CSRF-Token": csrf},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["max_concurrent_transfers"] == 3
    assert ok_patch.json()["theme_preference"] == "dark"

    # 9. Logout requires CSRF and revokes session
    assert auth_client.post("/api/v1/auth/logout").status_code == 403
    logout_res = auth_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout_res.status_code == 200
    assert auth_client.get("/api/v1/auth/me").status_code == 401

    # 10. Wrong password login fails (401)
    bad_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "WrongPassword!123"},
    )
    assert bad_login.status_code == 401

    # 11. Valid login succeeds and audit logs contain expected actions without secrets
    login_res = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "StrongPassword!123"},
    )
    assert login_res.status_code == 200
    new_csrf = login_res.json()["csrf_token"]
    assert new_csrf != csrf

    logs_res = auth_client.get("/api/v1/audit-logs")
    assert logs_res.status_code == 200
    actions = {entry["action"] for entry in logs_res.json()}
    assert {"auth.setup", "settings.updated", "auth.logout", "auth.login"}.issubset(actions)


def test_change_password_revokes_other_sessions(auth_client: TestClient) -> None:
    setup_res = auth_client.post(
        "/api/v1/auth/setup",
        json={"email": "owner@example.com", "password": "InitialPassword!123"},
    )
    assert setup_res.status_code == 201
    old_session_cookie = auth_client.cookies.get("tdrive_session")

    # Log in from a second device/session
    login_res = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "InitialPassword!123"},
    )
    assert login_res.status_code == 200
    csrf_second = login_res.json()["csrf_token"]

    # Change password from second session
    chg_res = auth_client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "InitialPassword!123",
            "new_password": "RotatedPassword!456",
        },
        headers={"X-CSRF-Token": csrf_second},
    )
    assert chg_res.status_code == 200

    # Current session stays valid
    assert auth_client.get("/api/v1/auth/me").status_code == 200

    # First session is revoked
    auth_client.cookies.set("tdrive_session", old_session_cookie or "")
    assert auth_client.get("/api/v1/auth/me").status_code == 401
