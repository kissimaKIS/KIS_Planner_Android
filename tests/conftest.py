import pytest


@pytest.fixture
def gerant(client, django_user_model, monkeypatch):
    """Client connecté en superuser, licence considérée valide."""
    import core.middleware as mw
    monkeypatch.setattr(mw, "check_license", lambda: True)
    user = django_user_model.objects.create_superuser("kis", "k@x.y", "pw-test-123")
    client.force_login(user)
    return client
