import pytest
from django.test import Client
from rest_framework.test import APIClient


def test_health_reports_ok() -> None:
    response = APIClient().get("/api/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_rejects_writes() -> None:
    response = APIClient().post("/api/health/", {}, format="json")

    assert response.status_code == 405


@pytest.mark.parametrize("method", ["get", "head"])
def test_the_hosts_probe_is_answered_whatever_host_name_it_uses(method: str) -> None:
    # A platform may probe by an internal address that is not an allowed host.
    response = getattr(Client(), method)("/api/health/", headers={"Host": "10.201.3.4:10000"})

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert "Content-Security-Policy" in response


def test_every_other_address_still_refuses_an_unknown_host_name() -> None:
    response = Client().get("/api/places/?q=denver", headers={"Host": "10.201.3.4:10000"})

    assert response.status_code == 400
