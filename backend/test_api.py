"""Automated pytest suite verifying KhetSetu APIs, privacy isolation, pooling, agents, buyer orders, and WhatsApp webhook."""

import os
import sys
from pathlib import Path
import tempfile

# Use an isolated temporary SQLite DB for tests so seeded dev DB stays clean
TMP_DB = Path(tempfile.gettempdir()) / "khetsetu_test.db"
if TMP_DB.exists():
    TMP_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TMP_DB.as_posix()}"

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402


def test_full_khetsetu_flows():
    with TestClient(app) as client:
        # 1. Health & Metadata
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        meta = client.get("/api/metadata")
        assert meta.status_code == 200
        meta_data = meta.json()
        assert len(meta_data["crops"]) >= 8
        assert len(meta_data["clusters"]) >= 6

        # 2. Pools & Privacy isolation (no farmer PII leaked)
        pools_resp = client.get("/api/pools")
        assert pools_resp.status_code == 200
        pools = pools_resp.json()["pools"]
        assert len(pools) >= 7
        for p in pools:
            assert "farmer_name" not in p
            assert "phone" not in p
            assert "farmer_count" in p

        # 3. Farmer crop submission -> Minimum 200 kg check + Virtual Pool + Area Agent
        too_small = client.post(
            "/api/farmers/crops",
            json={
                "farmer_name": "हरिशंकर मौर्य",
                "phone": "9839554433",
                "village": "Rampur",
                "district": "Barabanki",
                "crop_type": "potato",
                "quantity_kg": 150,
                "expected_ready_date": "2026-12-20",
                "source": "web",
            },
        )
        assert too_small.status_code == 422

        wa_too_small = client.post(
            "/webhook/whatsapp",
            json={"from": "whatsapp:+919999888811", "body": "50 kg aloo", "profile_name": "Test"},
        )
        assert wa_too_small.status_code == 200
        assert wa_too_small.json()["status"] == "below_minimum"

        initial_potato_pool = next(p for p in pools if p["crop_key"] == "potato")
        before_kg = initial_potato_pool["current_quantity_kg"]

        sub_resp = client.post(
            "/api/farmers/crops",
            json={
                "farmer_name": "हरिशंकर मौर्य",
                "phone": "9839554433",
                "village": "Rampur",
                "district": "Barabanki",
                "crop_type": "potato",
                "quantity_kg": 450,
                "expected_ready_date": "2026-12-20",
                "source": "web",
            },
        )
        assert sub_resp.status_code == 200
        sub_data = sub_resp.json()
        assert sub_data["success"] is True
        assert sub_data["privacy_protected"] is True
        assert sub_data["pricing_breakdown"]["gross_inr"] == round(450 * 19.5)
        assert sub_data["pricing_breakdown"]["net_payout_inr"] < sub_data["pricing_breakdown"]["gross_inr"]
        assert sub_data["pricing_breakdown"]["extra_profit_inr"] > 0
        assert sub_data["pool"]["current_quantity_kg"] == before_kg + 450
        assert sub_data["assigned_agent"]["name_en"] == "Rajesh Kumar Verma"

        # Verify guest & farmer cannot access B2B buyer dashboard endpoints, and pools stay PII-free
        guest_lots = client.get("/api/buyer/lots")
        assert guest_lots.status_code == 401

        # Login as demo buyer to test B2B buyer dashboard endpoints
        buyer_login = client.post(
            "/api/auth/login",
            json={"identifier": "ananya.freshcart@gmail.com", "password": "buyer123"},
        )
        assert buyer_login.status_code == 200
        b_token = buyer_login.json()["token"]

        buyer_lots = client.get("/api/buyer/lots", headers={"Authorization": f"Bearer {b_token}"})
        assert buyer_lots.status_code == 200
        raw_buyer_text = buyer_lots.text
        assert "हरिशंकर मौर्य" not in raw_buyer_text
        assert "9839554433" not in raw_buyer_text

        # 4. WhatsApp Webhook (JSON conversational flow + one-shot Twilio TwiML)
        wa_step1 = client.post(
            "/webhook/whatsapp",
            json={"from": "whatsapp:+919999888877", "body": "500 kg aloo", "profile_name": "Suresh"},
        )
        assert wa_step1.status_code == 200
        assert wa_step1.json()["status"] == "awaiting_details"

        wa_step2 = client.post(
            "/webhook/whatsapp",
            json={"from": "whatsapp:+919999888877", "body": "Sehore, Suresh Patel"},
        )
        assert wa_step2.status_code == 200
        assert wa_step2.json()["status"] == "registered"
        assert wa_step2.json()["registration"]["assigned_agent"]["name_en"] == "Sunita Patel"

        # Twilio form-encoded TwiML check
        twiml_resp = client.post(
            "/webhook/whatsapp",
            data={"From": "whatsapp:+919888777666", "Body": "2 quintal gehu, Sehore, Mohan", "ProfileName": "Mohan"},
        )
        assert twiml_resp.status_code == 200
        assert "<Response><Message>" in twiml_resp.text

        # 5. Corporate Buyer Bulk Order placement (authenticated as buyer)
        target_lot = next(
            l for l in buyer_lots.json()["lots"] if l["current_quantity_kg"] >= 1000 and l["status"] != "sold"
        )
        order_resp = client.post(
            "/api/buyer/orders",
            headers={"Authorization": f"Bearer {b_token}"},
            json={
                "pool_id": target_lot["id"],
                "buyer_company": "BharatFresh Retail Ltd",
                "contact_person": "Vikram Mehta",
                "buyer_phone": "+91 98100 12345",
                "buyer_email": "buy@bharatfresh.in",
                "ordered_kg": 1000,
                "delivery_city": "Delhi NCR",
                "notes": "Deliver to Okhla Hub",
            },
        )
        assert order_resp.status_code == 200
        order_data = order_resp.json()
        assert order_data["success"] is True
        assert order_data["order"]["ordered_kg"] == 1000
        assert order_data["order"]["order_code"].startswith("KS-ORD-")

        # 6. Auth (Register with Location -> Login via Gmail & Mobile -> Personal Dashboards)
        loc_short = client.get("/api/locations/search?q=se")
        assert loc_short.status_code == 200
        assert loc_short.json()["locations"] == []

        loc_three = client.get("/api/locations/search?q=seh")
        assert loc_three.status_code == 200
        assert any("Sehore" in l["label"] for l in loc_three.json()["locations"])

        rev = client.get("/api/locations/reverse?lat=23.203&lng=77.084")
        assert rev.status_code == 200
        assert rev.json()["location"]["state"]

        # Registration without OTP must be rejected
        reg_no_otp = client.post(
            "/api/auth/register",
            json={
                "role": "farmer",
                "full_name": "कल्लू प्रसाद",
                "email": "kallu.farmer@gmail.com",
                "phone": "9812345670",
                "password": "pass123",
                "village": "Sehore",
                "district": "Sehore",
                "state": "Madhya Pradesh",
            },
        )
        assert reg_no_otp.status_code == 400

        # Send OTP -> Reject wrong OTP -> Verify correct OTP -> Register
        otp_send = client.post(
            "/api/auth/send-otp",
            json={"email": "kallu.farmer@gmail.com", "phone": "9812345670"},
        )
        assert otp_send.status_code == 200
        demo_otp = otp_send.json()["demo_otp"]
        assert len(demo_otp) == 6

        bad_verify = client.post(
            "/api/auth/verify-otp",
            json={"target": "9812345670", "otp_code": "000000"},
        )
        assert bad_verify.status_code == 400

        good_verify = client.post(
            "/api/auth/verify-otp",
            json={"target": "9812345670", "otp_code": demo_otp},
        )
        assert good_verify.status_code == 200

        reg_farmer = client.post(
            "/api/auth/register",
            json={
                "role": "farmer",
                "full_name": "कल्लू प्रसाद",
                "email": "kallu.farmer@gmail.com",
                "phone": "9812345670",
                "password": "pass123",
                "otp_code": demo_otp,
                "village": "Sehore",
                "district": "Sehore",
                "state": "Madhya Pradesh",
                "latitude": 23.203,
                "longitude": 77.0844,
            },
        )
        assert reg_farmer.status_code == 200
        f_token = reg_farmer.json()["token"]

        # Farmer role must be blocked from B2B buyer dashboard endpoints
        farmer_blocked = client.get("/api/buyer/lots", headers={"Authorization": f"Bearer {f_token}"})
        assert farmer_blocked.status_code == 403

        # Login with Mobile Number
        login_mobile = client.post("/api/auth/login", json={"identifier": "9812345670", "password": "pass123"})
        assert login_mobile.status_code == 200
        # Login with Gmail
        login_gmail = client.post("/api/auth/login", json={"identifier": "kallu.farmer@gmail.com", "password": "pass123"})
        assert login_gmail.status_code == 200

        # Submit crop while logged in -> appears in Farmer Dashboard
        client.post(
            "/api/farmers/crops",
            headers={"Authorization": f"Bearer {f_token}"},
            json={
                "farmer_name": "कल्लू प्रसाद",
                "phone": "9812345670",
                "village": "Sehore",
                "district": "Sehore",
                "crop_type": "wheat",
                "quantity_kg": 350,
                "expected_ready_date": "2026-12-22",
                "source": "web",
            },
        )
        f_dash = client.get("/api/account/farmer/dashboard", headers={"Authorization": f"Bearer {f_token}"})
        assert f_dash.status_code == 200
        assert f_dash.json()["summary"]["total_submissions"] >= 1
        assert f_dash.json()["profile"]["email"] == "kallu.farmer@gmail.com"

        # Demo buyer login -> Buyer Dashboard
        demo_buyer_login = client.post(
            "/api/auth/login",
            json={"identifier": "ananya.freshcart@gmail.com", "password": "buyer123"},
        )
        assert demo_buyer_login.status_code == 200
        b_token = demo_buyer_login.json()["token"]
        b_dash = client.get("/api/account/buyer/dashboard", headers={"Authorization": f"Bearer {b_token}"})
        assert b_dash.status_code == 200
        assert b_dash.json()["summary"]["total_orders"] >= 1
        assert b_dash.json()["profile"]["company_name"] == "FreshCart Retail India Pvt Ltd"

        # Buyer role must be blocked from farmer dashboard and crop submission endpoints
        buyer_blocked_dash = client.get("/api/account/farmer/dashboard", headers={"Authorization": f"Bearer {b_token}"})
        assert buyer_blocked_dash.status_code == 403
        buyer_blocked_crop = client.post(
            "/api/farmers/crops",
            headers={"Authorization": f"Bearer {b_token}"},
            json={
                "farmer_name": "Ananya",
                "phone": "9811145001",
                "village": "Mumbai",
                "district": "Mumbai",
                "crop_type": "potato",
                "quantity_kg": 250,
                "expected_ready_date": "2026-12-25",
            },
        )
        assert buyer_blocked_crop.status_code == 403

        # Farmer role must be blocked from buyer dashboard endpoint
        farmer_blocked_dash = client.get("/api/account/buyer/dashboard", headers={"Authorization": f"Bearer {f_token}"})
        assert farmer_blocked_dash.status_code == 403

        # 8. Agent Dashboard (KhetSetu-issued credentials + 3-step approval workflow)
        assert client.get("/api/account/agent/dashboard", headers={"Authorization": f"Bearer {f_token}"}).status_code == 403
        assert client.get("/api/account/agent/dashboard", headers={"Authorization": f"Bearer {b_token}"}).status_code == 403

        agent_login = client.post(
            "/api/auth/login",
            json={"identifier": "rajesh.agent@khetsetu.in", "password": "agent123"},
        )
        assert agent_login.status_code == 200
        a_token = agent_login.json()["token"]

        ag_dash = client.get("/api/account/agent/dashboard", headers={"Authorization": f"Bearer {a_token}"})
        assert ag_dash.status_code == 200
        assignments = ag_dash.json()["assignments"]
        target_asg = next(a for a in assignments if a["farmer"]["farmer_name"] == "हरिशंकर मौर्य")
        asg_id = target_asg["assignment_id"]

        s1 = client.post(
            f"/api/agent/assignments/{asg_id}/schedule-visit",
            headers={"Authorization": f"Bearer {a_token}"},
            json={"visit_datetime": "2026-12-14 10:30 AM", "notes": "Rampur center"},
        )
        assert s1.status_code == 200
        assert s1.json()["status"] == "visit_scheduled"

        s2 = client.post(
            f"/api/agent/assignments/{asg_id}/quality-check",
            headers={"Authorization": f"Bearer {a_token}"},
            json={"quality_grade": "verified_grade_a", "notes": "Clean grade A"},
        )
        assert s2.status_code == 200
        assert s2.json()["status"] == "quality_checked"

        s3 = client.post(
            f"/api/agent/assignments/{asg_id}/approve",
            headers={"Authorization": f"Bearer {a_token}"},
            json={"notes": "Ready for lot"},
        )
        assert s3.status_code == 200
        assert s3.json()["status"] == "approved"

        # 9. Crop Market Insights (quality-wise mandi vs KhetSetu, demand in kg, forecast & Hold/Sell advice)
        ins_wheat = client.get("/api/crops/wheat/market-insights")
        assert ins_wheat.status_code == 200
        iw = ins_wheat.json()
        assert len(iw["quality_tiers"]) == 3
        assert iw["demand"]["current_demand_kg"] > 0
        assert iw["demand"]["future_demand_kg"] > iw["demand"]["current_demand_kg"]
        assert iw["forecast"]["predicted_30d_kg"] > iw["crop"]["khetsetu_rate_kg"]
        assert iw["forecast"]["recommendation_action"] == "hold"

        ins_tom = client.get("/api/crops/tomato/market-insights")
        assert ins_tom.status_code == 200
        assert ins_tom.json()["forecast"]["recommendation_action"] == "sell_now"

        # 7. District-specific multi-village pools & local Area Agents (with OTP)
        ind_otp = client.post(
            "/api/auth/send-otp",
            json={"email": "satish.indore@gmail.com", "phone": "9827012345"},
        ).json()["demo_otp"]
        indore_reg = client.post(
            "/api/auth/register",
            json={
                "role": "farmer",
                "full_name": "सतीश पाटीदार",
                "email": "satish.indore@gmail.com",
                "phone": "9827012345",
                "password": "pass123",
                "otp_code": ind_otp,
                "village": "Indore",
                "district": "Indore",
                "state": "Madhya Pradesh",
            },
        )
        assert indore_reg.status_code == 200
        ind_token = indore_reg.json()["token"]

        local_pools = client.get("/api/pools?scope=local", headers={"Authorization": f"Bearer {ind_token}"})
        assert local_pools.status_code == 200
        p_list = local_pools.json()["pools"]
        assert len(p_list) >= 3
        villages_found = {p["village_name_en"] for p in p_list}
        assert len(villages_found) >= 3
        assert all(p["is_local_match"] for p in p_list)

        local_agents = client.get("/api/agents?scope=local", headers={"Authorization": f"Bearer {ind_token}"})
        assert local_agents.status_code == 200
        a_list = local_agents.json()["agents"]
        assert len(a_list) >= 2
        assert all(a["is_local_match"] for a in a_list)

        # 10. Full Approved Crop Live Tracking + Farmer Bank Details + 50/30/20 Escrow & Payout Distribution
        demo_f_login = client.post(
            "/api/auth/login",
            json={"identifier": "ramlal.kisan@gmail.com", "password": "kisan123"},
        )
        assert demo_f_login.status_code == 200
        df_token = demo_f_login.json()["token"]

        df_crop = client.post(
            "/api/farmers/crops",
            headers={"Authorization": f"Bearer {df_token}"},
            json={
                "farmer_name": "रामलाल यादव",
                "phone": "9839100001",
                "village": "Rampur Kalan",
                "district": "Barabanki",
                "crop_type": "potato",
                "quantity_kg": 250,
                "expected_ready_date": "2026-12-20",
            },
        )
        assert df_crop.status_code == 200
        pool_id_escrow = df_crop.json()["pool"]["id"]

        # Agent approves Ramlal's latest submission
        ag_tasks = client.get("/api/account/agent/dashboard", headers={"Authorization": f"Bearer {a_token}"}).json()["assignments"]
        ramlal_asg = next(a for a in ag_tasks if a["farmer"]["quantity_kg"] == 250 and a["farmer"]["farmer_name"] == "रामलाल यादव")
        r_asg_id = ramlal_asg["assignment_id"]
        assert client.post(f"/api/agent/assignments/{r_asg_id}/schedule-visit", headers={"Authorization": f"Bearer {a_token}"}, json={"visit_datetime": "2026-12-13 09:00 AM"}).status_code == 200
        assert client.post(f"/api/agent/assignments/{r_asg_id}/quality-check", headers={"Authorization": f"Bearer {a_token}"}, json={"quality_grade": "verified_grade_a"}).status_code == 200
        assert client.post(f"/api/agent/assignments/{r_asg_id}/approve", headers={"Authorization": f"Bearer {a_token}"}, json={"notes": "OK"}).status_code == 200

        # Farmer saves Bank Details after approval
        save_bank = client.post(
            "/api/account/farmer/bank-details",
            headers={"Authorization": f"Bearer {df_token}"},
            json={
                "account_holder_name": "Ramlal Yadav",
                "bank_name": "State Bank of India",
                "account_number": "329001234821",
                "ifsc_code": "SBIN0001234",
                "upi_id": "ramlal@upi",
            },
        )
        assert save_bank.status_code == 200
        assert save_bank.json()["user"]["bank_details"]["saved"] is True

        # Buyer places order on that pool -> 50% booking payment recorded
        escrow_order = client.post(
            "/api/buyer/orders",
            headers={"Authorization": f"Bearer {b_token}"},
            json={
                "pool_id": pool_id_escrow,
                "buyer_company": "FreshCart Retail India Pvt Ltd",
                "contact_person": "Ananya Sharma",
                "buyer_phone": "9811145001",
                "buyer_email": "ananya.freshcart@gmail.com",
                "ordered_kg": 1000,
                "delivery_city": "Mumbai, MH",
            },
        )
        assert escrow_order.status_code == 200
        eo_data = escrow_order.json()["order"]
        assert eo_data["payment_stage"] == "50_percent_paid"
        assert eo_data["amount_paid_inr"] == round(eo_data["total_amount_inr"] * 0.50, 2)
        eo_code = eo_data["order_code"]

        # Paying +30% before loading must be blocked
        assert client.post(f"/api/buyer/orders/{eo_code}/pay-milestone", headers={"Authorization": f"Bearer {b_token}"}).status_code == 400

        # Agent marks Loading Completed -> automatically releases Farmer payout & unlocks Buyer +30%
        load_upd = client.post(
            f"/api/agent/pools/{pool_id_escrow}/logistics",
            headers={"Authorization": f"Bearer {a_token}"},
            json={
                "current_stage": "loading_completed",
                "current_location": "Barabanki Logistics Hub",
                "expected_delivery_date": "2026-12-16",
                "note": "Truck loaded & sealed",
            },
        )
        assert load_upd.status_code == 200
        assert load_upd.json()["payouts_released_count"] >= 1
        assert load_upd.json()["shipment"]["current_location"] == "Barabanki Logistics Hub"

        # Farmer Dashboard shows approved crop, live checkpoints, ETA, and Paid status
        df_dash = client.get("/api/account/farmer/dashboard", headers={"Authorization": f"Bearer {df_token}"}).json()
        assert df_dash["summary"]["approved_count"] >= 1
        ap_item = df_dash["approved_crops"][0]
        assert ap_item["payout"]["payout_status"] == "paid"
        assert ap_item["payout"]["tx_ref"].startswith("KS-UTR-")
        assert ap_item["shipment"]["current_location"] == "Barabanki Logistics Hub"

        # Buyer pays +30% (to 80%)
        pay30 = client.post(f"/api/buyer/orders/{eo_code}/pay-milestone", headers={"Authorization": f"Bearer {b_token}"})
        assert pay30.status_code == 200
        assert pay30.json()["payment_stage"] == "80_percent_paid"

        # Agent marks Delivered -> Buyer pays final +20% (to 100%)
        del_upd = client.post(
            f"/api/agent/pools/{pool_id_escrow}/logistics",
            headers={"Authorization": f"Bearer {a_token}"},
            json={"current_stage": "delivered", "current_location": "Mumbai FreshCart Hub", "note": "Unloaded"},
        )
        assert del_upd.status_code == 200

        pay20 = client.post(f"/api/buyer/orders/{eo_code}/pay-milestone", headers={"Authorization": f"Bearer {b_token}"})
        assert pay20.status_code == 200
        assert pay20.json()["payment_stage"] == "100_percent_paid"
        assert pay20.json()["amount_paid_inr"] == pay20.json()["total_amount_inr"]


