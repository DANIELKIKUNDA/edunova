import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.modules.institutional_analytics.infrastructure.sqlalchemy_repo import SqlAlchemyInstitutionalAnalyticsRepository


from split_services import institutional_analytics_repo

def test_missing_ledger_table_is_reported_without_leaking_sqlalchemy():
    repo = institutional_analytics_repo(sessionmaker(create_engine("sqlite://")))
    with pytest.raises(RuntimeError, match="live_release_ledger_unavailable"):
        repo.check_or_lock_live_release("campus", {}, {}, "s" * 32)
