"""A suspended order still needs physical confirmation after the sales deadline."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from test_team_flow_postgres import schema, scope, shop
from test_team_sales_postgres import Drive, editor
from test_team_sales_postgres import drive as drive

from marketplace.integrations.team_sales import TeamConflict, TeamSales

pytestmark = pytest.mark.integration


def test_an_early_closure_requires_the_suspended_orders_compensation(drive: Drive) -> None:
    blue, white = drive.paid().sale.lines
    with drive.as_actor(editor) as sales:
        sales.adjust(drive.member, uuid4(), 10_000, white.id)
    # The synthetic workshop order and every decision after it are rolled back.
    with schema.connect() as db:
        scope(db)
        db.execute(
            text("SELECT set_config('app.purchase_session',:proof,true)"),
            {"proof": drive.sessions[editor]},
        )
        params = {"shop": shop, "campaign": drive.id, "order": uuid4(), "line": blue.id}
        db.execute(
            text("""
                UPDATE campaigns SET phase='refunding'
                WHERE store_id=:shop AND id=:campaign AND closes_at>clock_timestamp()
            """),
            params,
        )
        sales = TeamSales(db, shop, drive.id, editor)
        with pytest.raises(TeamConflict):
            sales.compensate()
        db.execute(
            text("""
                INSERT INTO factory_orders(
                    store_id,campaign_id,id,revision,grid_revision,state,pieces)
                VALUES(:shop,:campaign,:order,1,1,'suspended',
                    jsonb_build_array(jsonb_build_object('line',CAST(:line AS uuid))))
            """),
            params,
        )
        with pytest.raises(TeamConflict):
            sales.compensate()
        # Even after the commercial deadline, suspension alone cannot certify
        # that the workshop has stopped cutting. Restore the original deadline.
        with db.begin_nested() as trial:
            db.execute(
                text("""
                    UPDATE campaigns SET closes_at=clock_timestamp()-interval '1 minute'
                    WHERE store_id=:shop AND id=:campaign
                """),
                params,
            )
            with pytest.raises(TeamConflict):
                sales.compensate()
            trial.rollback()
        db.execute(
            text("""
                UPDATE factory_orders SET compensated=true
                WHERE store_id=:shop AND campaign_id=:campaign AND state='suspended'
            """),
            params,
        )
        (settling,) = sales.compensate()
        assert not settling.active
        assert settling.blocked
        assert sales.compensate() == (settling,)
        book = sales.read(drive.member).payment
        assert book.pending_cents == 20_000
        assert len(book.adjustments) == 2
        assert {claim.line_id for claim in book.adjustments} == {blue.id, white.id}
