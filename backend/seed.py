"""Pre-seed realistic Indian rural villages, local Area Agents, virtual crop pools, and sample orders."""

from datetime import date, timedelta
import re
from sqlalchemy.orm import Session
from auth import hash_password
from models import (
    AgentAssignment,
    AreaAgent,
    BuyerOrder,
    FarmerSubmission,
    PoolShipment,
    UserAccount,
    VillageCluster,
    VirtualPool,
)
from services import ensure_pool_shipment, ensure_submission_payout


def seed_database(db: Session) -> None:
    """Populate initial realistic Indian agricultural demo data if tables are empty."""
    if db.query(AreaAgent).count() > 0:
        return

    agents = [
        AreaAgent(
            agent_code="AGT-UP-01",
            name_en="Rajesh Kumar Verma",
            name_hi="राजेश कुमार वर्मा",
            phone="+91 98390 44120",
            whatsapp_number="+91 98390 44120",
            avatar_initials="RV",
            avatar_color="#1B7A43",
            zone_name_en="Rampur - Barabanki Cluster",
            zone_name_hi="रामपुर - बाराबंकी क्लस्टर",
            district="Barabanki",
            experience_years=6,
            rating=4.9,
            verified_lots_count=48,
        ),
        AreaAgent(
            agent_code="AGT-MP-02",
            name_en="Sunita Patel",
            name_hi="सुनीता पटेल",
            phone="+91 98262 71504",
            whatsapp_number="+91 98262 71504",
            avatar_initials="SP",
            avatar_color="#B45309",
            zone_name_en="Sehore - Malwa Wheat Belt",
            zone_name_hi="सीहोर - मालवा गेहूं बेल्ट",
            district="Sehore",
            experience_years=5,
            rating=4.9,
            verified_lots_count=62,
        ),
        AreaAgent(
            agent_code="AGT-MH-03",
            name_en="Mahesh Deshmukh",
            name_hi="महेश देशमुख",
            phone="+91 94222 89310",
            whatsapp_number="+91 94222 89310",
            avatar_initials="MD",
            avatar_color="#0F766E",
            zone_name_en="Niphad - Nashik Onion Hub",
            zone_name_hi="निफाड़ - नासिक प्याज केंद्र",
            district="Nashik",
            experience_years=7,
            rating=4.8,
            verified_lots_count=79,
        ),
        AreaAgent(
            agent_code="AGT-HR-04",
            name_en="Harpreet Singh Gill",
            name_hi="हरप्रीत सिंह गिल",
            phone="+91 98120 33678",
            whatsapp_number="+91 98120 33678",
            avatar_initials="HG",
            avatar_color="#15803D",
            zone_name_en="Karnal - Tarori Grain Cluster",
            zone_name_hi="करनाल - तरावड़ी अनाज क्लस्टर",
            district="Karnal",
            experience_years=8,
            rating=4.9,
            verified_lots_count=91,
        ),
        AreaAgent(
            agent_code="AGT-RJ-05",
            name_en="Vikram Rathore",
            name_hi="विक्रम राठौड़",
            phone="+91 99280 51209",
            whatsapp_number="+91 99280 51209",
            avatar_initials="VR",
            avatar_color="#5C4033",
            zone_name_en="Alwar - Sikar Mustard Zone",
            zone_name_hi="अलवर - सीकर सरसों क्षेत्र",
            district="Alwar",
            experience_years=4,
            rating=4.7,
            verified_lots_count=35,
        ),
        AreaAgent(
            agent_code="AGT-GJ-06",
            name_en="Kiranbhai Chaudhary",
            name_hi="किरणभाई चौधरी",
            phone="+91 98250 67411",
            whatsapp_number="+91 98250 67411",
            avatar_initials="KC",
            avatar_color="#166534",
            zone_name_en="Anand - Kheda Fresh Produce",
            zone_name_hi="आणंद - खेड़ा ताज़ा उपज केंद्र",
            district="Anand",
            experience_years=5,
            rating=4.8,
            verified_lots_count=44,
        ),
    ]
    db.add_all(agents)
    db.flush()

    clusters = [
        VillageCluster(
            cluster_code="CL-UP-RMP",
            village_name_en="Rampur Kalan",
            village_name_hi="रामपुर कलां",
            district_en="Barabanki",
            district_hi="बाराबंकी",
            state_en="Uttar Pradesh",
            state_hi="उत्तर प्रदेश",
            keywords="rampur,barabanki,lucknow,sitapur,up,रामपुर,बाराबंकी,लखनऊ",
            agent_id=agents[0].id,
        ),
        VillageCluster(
            cluster_code="CL-MP-SHR",
            village_name_en="Ashta - Sehore",
            village_name_hi="आष्टा - सीहोर",
            district_en="Sehore",
            district_hi="सीहोर",
            state_en="Madhya Pradesh",
            state_hi="मध्य प्रदेश",
            keywords="sehore,ashta,bhopal,indore,dewas,mp,सीहोर,भोपाल,इंदौर,देवास",
            agent_id=agents[1].id,
        ),
        VillageCluster(
            cluster_code="CL-MH-NPD",
            village_name_en="Lasalgaon - Niphad",
            village_name_hi="लासलगांव - निफाड़",
            district_en="Nashik",
            district_hi="नासिक",
            state_en="Maharashtra",
            state_hi="महाराष्ट्र",
            keywords="niphad,lasalgaon,nashik,pune,maharashtra,निफाड़,नासिक,लासलगांव",
            agent_id=agents[2].id,
        ),
        VillageCluster(
            cluster_code="CL-HR-KNL",
            village_name_en="Nilokheri - Karnal",
            village_name_hi="नीलोखेड़ी - करनाल",
            district_en="Karnal",
            district_hi="करनाल",
            state_en="Haryana",
            state_hi="हरियाणा",
            keywords="karnal,nilokheri,kurukshetra,panipat,haryana,punjab,करनाल,हरियाणा",
            agent_id=agents[3].id,
        ),
        VillageCluster(
            cluster_code="CL-RJ-ALW",
            village_name_en="Behror - Alwar",
            village_name_hi="बहरोड़ - अलवर",
            district_en="Alwar",
            district_hi="अलवर",
            state_en="Rajasthan",
            state_hi="राजस्थान",
            keywords="alwar,behror,sikar,jaipur,rajasthan,अलवर,सीकर,जयपुर",
            agent_id=agents[4].id,
        ),
        VillageCluster(
            cluster_code="CL-GJ-AND",
            village_name_en="Borsad - Anand",
            village_name_hi="बोरसद - आणंद",
            district_en="Anand",
            district_hi="आणंद",
            state_en="Gujarat",
            state_hi="गुजरात",
            keywords="anand,borsad,kheda,ahmedabad,gujarat,आणंद,गुजरात",
            agent_id=agents[5].id,
        ),
    ]
    db.add_all(clusters)
    db.flush()

    today = date.today()
    pools = [
        VirtualPool(
            pool_code="KS-LOT-101",
            crop_key="potato",
            cluster_id=clusters[0].id,
            target_quantity_kg=5000,
            current_quantity_kg=3800,
            farmer_count=9,
            quality_status="verified_grade_a",
            price_per_kg_inr=19.5,
            expected_ready_date=(today + timedelta(days=2)).isoformat(),
            status="open",
        ),
        VirtualPool(
            pool_code="KS-LOT-102",
            crop_key="wheat",
            cluster_id=clusters[1].id,
            target_quantity_kg=5000,
            current_quantity_kg=4600,
            farmer_count=11,
            quality_status="verified_grade_a",
            price_per_kg_inr=25.0,
            expected_ready_date=(today + timedelta(days=1)).isoformat(),
            status="ready_for_sale",
        ),
        VirtualPool(
            pool_code="KS-LOT-103",
            crop_key="onion",
            cluster_id=clusters[2].id,
            target_quantity_kg=5000,
            current_quantity_kg=5000,
            farmer_count=14,
            quality_status="verified_grade_a",
            price_per_kg_inr=24.0,
            expected_ready_date=today.isoformat(),
            status="ready_for_sale",
        ),
        VirtualPool(
            pool_code="KS-LOT-104",
            crop_key="soybean",
            cluster_id=clusters[1].id,
            target_quantity_kg=4000,
            current_quantity_kg=3350,
            farmer_count=8,
            quality_status="verified_organic",
            price_per_kg_inr=46.0,
            expected_ready_date=(today + timedelta(days=3)).isoformat(),
            status="ready_for_sale",
        ),
        VirtualPool(
            pool_code="KS-LOT-105",
            crop_key="paddy",
            cluster_id=clusters[3].id,
            target_quantity_kg=4000,
            current_quantity_kg=3400,
            farmer_count=7,
            quality_status="verified_grade_a",
            price_per_kg_inr=34.0,
            expected_ready_date=(today + timedelta(days=2)).isoformat(),
            status="ready_for_sale",
        ),
        VirtualPool(
            pool_code="KS-LOT-106",
            crop_key="mustard",
            cluster_id=clusters[4].id,
            target_quantity_kg=3500,
            current_quantity_kg=2100,
            farmer_count=6,
            quality_status="pending_check",
            price_per_kg_inr=54.0,
            expected_ready_date=(today + timedelta(days=4)).isoformat(),
            status="open",
        ),
        VirtualPool(
            pool_code="KS-LOT-107",
            crop_key="tomato",
            cluster_id=clusters[5].id,
            target_quantity_kg=3000,
            current_quantity_kg=2550,
            farmer_count=10,
            quality_status="verified_grade_a",
            price_per_kg_inr=22.0,
            expected_ready_date=(today + timedelta(days=1)).isoformat(),
            status="ready_for_sale",
        ),
    ]
    db.add_all(pools)
    db.flush()

    # Private farmer seed records (never exposed in public/buyer APIs)
    sample_submissions = [
        FarmerSubmission(
            tracking_code="KS-FRM-2101",
            farmer_name="रामलाल यादव",
            phone="9839100001",
            village_input="Rampur Kalan",
            district_input="Barabanki",
            cluster_id=clusters[0].id,
            crop_key="potato",
            quantity_kg=450,
            expected_ready_date=(today + timedelta(days=2)).isoformat(),
            source="whatsapp",
            pool_id=pools[0].id,
            agent_id=agents[0].id,
        ),
        FarmerSubmission(
            tracking_code="KS-FRM-2102",
            farmer_name="कमला देवी",
            phone="9826100002",
            village_input="Ashta",
            district_input="Sehore",
            cluster_id=clusters[1].id,
            crop_key="wheat",
            quantity_kg=600,
            expected_ready_date=(today + timedelta(days=1)).isoformat(),
            source="web",
            pool_id=pools[1].id,
            agent_id=agents[1].id,
        ),
    ]
    db.add_all(sample_submissions)

    sample_orders = [
        BuyerOrder(
            order_code="KS-ORD-8801",
            pool_id=pools[2].id,
            buyer_company="FreshCart Retail India Pvt Ltd",
            contact_person="Ananya Sharma",
            buyer_phone="+91 98111 45001",
            buyer_email="procurement@freshcart.in",
            ordered_kg=2500,
            agreed_price_per_kg=24.0,
            total_amount_inr=60000.0,
            delivery_city="Mumbai, MH",
            notes="50 kg breathable mesh sacks required",
            status="confirmed",
            amount_paid_inr=30000.0,
            payment_stage="50_percent_paid",
            paid_50_at="12 Dec, 09:30 AM",
        ),
        BuyerOrder(
            order_code="KS-ORD-8802",
            pool_id=pools[1].id,
            buyer_company="Annapurna Agro Foods Ltd",
            contact_person="Siddharth Mehta",
            buyer_phone="+91 98200 77812",
            buyer_email="sourcing@annapurnafoods.in",
            ordered_kg=2000,
            agreed_price_per_kg=25.0,
            total_amount_inr=50000.0,
            delivery_city="Indore, MP",
            notes="Sharbati Grade-A lot",
            status="dispatched",
            amount_paid_inr=40000.0,
            payment_stage="80_percent_paid",
            paid_50_at="11 Dec, 11:00 AM",
            paid_30_at="12 Dec, 10:15 AM",
        ),
    ]
    db.add_all(sample_orders)
    db.commit()
    seed_demo_users(db)


def seed_demo_users(db: Session) -> None:
    """Ensure demo farmer, buyer, and KhetSetu-provisioned agent accounts + assignments exist."""
    demo_farmer = db.query(UserAccount).filter(UserAccount.email == "ramlal.kisan@gmail.com").first()
    if not demo_farmer:
        demo_farmer = UserAccount(
            user_code="KS-USR-1001",
            role="farmer",
            full_name="रामलाल यादव",
            email="ramlal.kisan@gmail.com",
            phone="9839100001",
            password_hash=hash_password("kisan123"),
            company_name="",
            village="Rampur Kalan",
            district="Barabanki",
            state="Uttar Pradesh",
            latitude=26.9255,
            longitude=81.1965,
            address_label="Rampur Kalan, Barabanki, Uttar Pradesh",
        )
        db.add(demo_farmer)
        db.flush()

    demo_buyer = db.query(UserAccount).filter(UserAccount.email == "ananya.freshcart@gmail.com").first()
    if not demo_buyer:
        demo_buyer = UserAccount(
            user_code="KS-USR-2001",
            role="buyer",
            full_name="Ananya Sharma",
            email="ananya.freshcart@gmail.com",
            phone="9811145001",
            password_hash=hash_password("buyer123"),
            company_name="FreshCart Retail India Pvt Ltd",
            village="Mumbai",
            district="Mumbai",
            state="Maharashtra",
            latitude=19.0760,
            longitude=72.8777,
            address_label="Mumbai, Maharashtra",
        )
        db.add(demo_buyer)
        db.flush()

    # Provision KhetSetu Area Agent login credentials (issued by KhetSetu)
    agents = db.query(AreaAgent).order_by(AreaAgent.id.asc()).all()
    for idx, ag in enumerate(agents[:3]):
        digits = re.sub(r"\D", "", ag.phone)[-10:]
        first_slug = ag.name_en.split()[0].lower()
        agent_email = f"{first_slug}.agent@khetsetu.in"
        if not db.query(UserAccount).filter(UserAccount.email == agent_email).first():
            phone_val = digits if not db.query(UserAccount).filter(UserAccount.phone == digits).first() else None
            ag_user = UserAccount(
                user_code=f"KS-AGT-USR-{idx + 1}",
                role="agent",
                full_name=ag.name_hi,
                email=agent_email,
                phone=phone_val,
                password_hash=hash_password("agent123"),
                agent_id=ag.id,
                village=ag.zone_name_en,
                district=ag.district,
                state="India",
                address_label=ag.zone_name_en,
            )
            db.add(ag_user)

    # Ensure pre-seeded submissions have AgentAssignment records so Demo Agent sees live tasks
    submissions = db.query(FarmerSubmission).all()
    for s in submissions:
        exists = db.query(AgentAssignment).filter(AgentAssignment.submission_id == s.id).first()
        if not exists:
            ag = db.query(AreaAgent).filter(AreaAgent.id == s.agent_id).first()
            ag_name_hi = ag.name_hi if ag else "KhetSetu एजेंट"
            ag_name_en = ag.name_en if ag else "KhetSetu Agent"
            db.add(
                AgentAssignment(
                    assignment_code=f"KS-AGT-{2100 + s.id}",
                    submission_id=s.id,
                    agent_id=s.agent_id,
                    pool_id=s.pool_id,
                    status="assigned",
                    next_step_hi=f"{ag_name_hi} जल्द ही {s.village_input} केंद्र पर गुणवत्ता जांच के लिए संपर्क करेंगे।",
                    next_step_en=f"{ag_name_en} will schedule quality verification at {s.village_input}.",
                )
            )

    sub = db.query(FarmerSubmission).filter(FarmerSubmission.tracking_code == "KS-FRM-2101").first()
    if sub and not sub.user_id:
        sub.user_id = demo_farmer.id
    ord_row = db.query(BuyerOrder).filter(BuyerOrder.order_code == "KS-ORD-8801").first()
    if ord_row and not ord_row.user_id:
        ord_row.user_id = demo_buyer.id
    # Ensure existing orders/submissions have shipment & payout rows initialized
    for o in db.query(BuyerOrder).all():
        if o.amount_paid_inr == 0 and o.total_amount_inr > 0:
            o.amount_paid_inr = round(o.total_amount_inr * 0.50, 2)
            o.payment_stage = "50_percent_paid"
        if o.pool:
            ensure_pool_shipment(db, o.pool)
    for s in db.query(FarmerSubmission).all():
        p = db.query(VirtualPool).filter(VirtualPool.id == s.pool_id).first()
        if p:
            ensure_submission_payout(db, s, p)
    db.commit()
