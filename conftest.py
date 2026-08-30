"""Shared pytest fixtures.

`django_db_setup` is overridden to seed 2000 synthetic orders once per test
session; every test marked `django_db` sees that data (its own writes still
roll back). Tests that need a specific dataset call `seed_demo` themselves in
`setUpTestData` — `seed_demo` flushes first, so they are unaffected.
"""

from io import StringIO

import pytest
from django.core.management import call_command


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        call_command(
            "seed_demo", "--orders", "2000", "--seed", "42", stdout=StringIO()
        )


@pytest.fixture
def demo_user(db, django_user_model):
    return django_user_model.objects.create_user("demo", password="demo1234")
