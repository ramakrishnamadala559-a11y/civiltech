"""Seed Andhra Pradesh reference departments, categories, and default SLA policies.

Note: Any boundary polygons seeded with `--include-test-boundaries` are strictly
non-authoritative synthetic bounding boxes for local development/testing only.
Production deployments MUST import licensed authoritative boundaries via
`python -m app.cli.import_gis_boundaries`.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.jurisdiction import (
    Department,
    GrievanceCategory,
    Jurisdiction,
    JurisdictionLevel,
    SLAPolicy,
)
from app.db.session import get_session_factory
from app.services.gis_service import import_geojson_boundaries

AP_DEPARTMENTS = [
    {
        "code": "MAUD",
        "name": "Municipal Administration & Urban Development",
        "name_te": "పురపాలక పరిపాలన మరియు పట్టణాభివృద్ధి",
        "description": (
            "Urban sanitation, street lights, municipal roads, drainage, civic services."
        ),
    },
    {
        "code": "PRRD",
        "name": "Panchayat Raj & Rural Development",
        "name_te": "పంచాయతీ రాజ్ మరియు గ్రామీణాభివృద్ధి",
        "description": (
            "Village secretariats, rural sanitation, panchayat roads, rural civic works."
        ),
    },
    {
        "code": "ENERGY",
        "name": "Energy & Power Distribution (APSPDCL/APEPDCL)",
        "name_te": "విద్యుత్ మరియు శక్తి పంపిణీ",
        "description": (
            "Transformer faults, power outages, street light lines, billing grievances."
        ),
    },
    {
        "code": "RWS",
        "name": "Rural Water Supply & Sanitation",
        "name_te": "గ్రామీణ నీటి సరఫరా మరియు పారిశుధ్యం",
        "description": "Drinking water pipelines, borewells, overhead tanks, water quality.",
    },
    {
        "code": "RB",
        "name": "Roads & Buildings",
        "name_te": "రోడ్లు మరియు భవనాలు",
        "description": "State highways, district roads, potholes, bridges, public buildings.",
    },
    {
        "code": "REVENUE",
        "name": "Revenue & Land Administration",
        "name_te": "రెవెన్యూ మరియు భూ పరిపాలన",
        "description": "Land records, certificates, disaster relief, encroachments.",
    },
    {
        "code": "HMFW",
        "name": "Health, Medical & Family Welfare",
        "name_te": "ఆరోగ్య, వైద్య మరియు కుటుంబ సంక్షేమం",
        "description": "PHC/CHC services, vector control, public health sanitation.",
    },
]

AP_CATEGORIES = [
    ("SANITATION", "Solid Waste & Sanitation", "పారిశుధ్యం మరియు చెత్త నిర్వహణ", "MAUD", "HIGH"),
    ("DRAINAGE", "Stormwater & Sewerage Drainage", "డ్రైనేజీ మరియు మురుగునీరు", "MAUD", "HIGH"),
    ("STREET_LIGHTS", "Street Lights Maintenance", "వీధి దీపాల మరమ్మతు", "ENERGY", "MEDIUM"),
    ("POWER_OUTAGE", "Power Supply & Transformer Fault", "విద్యుత్ సరఫరా అంతరాయం", "ENERGY", "CRITICAL"),
    ("DRINKING_WATER", "Drinking Water Supply & Leakage", "తాగునీటి సరఫరా", "RWS", "CRITICAL"),
    ("ROADS_POTHOLES", "Road Damage & Potholes", "రోడ్ల మరమ్మతు", "RB", "HIGH"),
    (
        "RURAL_CIVIC",
        "Village Secretariat & Panchayat Civic Issue",
        "గ్రామ సచివాలయ సేవలు",
        "PRRD",
        "MEDIUM",
    ),
    ("REVENUE_CERT", "Revenue Records & Certificates", "రెవెన్యూ రికార్డులు", "REVENUE", "MEDIUM"),
    ("PUBLIC_HEALTH", "Public Health & Mosquito Control", "ప్రజా ఆరోగ్యం", "HMFW", "HIGH"),
]

AP_DISTRICTS: list[dict[str, Any]] = [
    {
        "code": "AP-ASR",
        "lgd_code": "745",
        "name": "Alluri Sitharama Raju District",
        "name_te": "అల్లూరి సీతారామరాజు జిల్లా",
        "bbox": [82.10, 17.75, 82.95, 18.55],
    },
    {
        "code": "AP-ANP",
        "lgd_code": "744",
        "name": "Anakapalli District",
        "name_te": "అనకాపల్లి జిల్లా",
        "bbox": [82.55, 17.35, 83.15, 17.95],
    },
    {
        "code": "AP-ATP",
        "lgd_code": "502",
        "name": "Ananthapuramu District",
        "name_te": "అనంతపురం జిల్లా",
        "bbox": [76.85, 14.30, 77.95, 15.15],
    },
    {
        "code": "AP-ANM",
        "lgd_code": "753",
        "name": "Annamayya District",
        "name_te": "అన్నమయ్య జిల్లా",
        "bbox": [78.40, 13.45, 79.25, 14.30],
    },
    {
        "code": "AP-BPT",
        "lgd_code": "750",
        "name": "Bapatla District",
        "name_te": "బాపట్ల జిల్లా",
        "bbox": [80.05, 15.55, 80.85, 15.98],
    },
    {
        "code": "AP-CTR",
        "lgd_code": "503",
        "name": "Chittoor District",
        "name_te": "చిత్తూరు జిల్లా",
        "bbox": [78.30, 12.65, 79.25, 13.45],
    },
    {
        "code": "AP-KNS",
        "lgd_code": "747",
        "name": "Dr. B.R. Ambedkar Konaseema District",
        "name_te": "డాక్టర్ బి.ఆర్. అంబేడ్కర్ కోనసీమ జిల్లా",
        "bbox": [81.75, 16.40, 82.40, 16.85],
    },
    {
        "code": "AP-EGD",
        "lgd_code": "505",
        "name": "East Godavari District",
        "name_te": "తూర్పు గోదావరి జిల్లా",
        "bbox": [81.55, 16.80, 82.05, 17.35],
    },
    {
        "code": "AP-ELR",
        "lgd_code": "748",
        "name": "Eluru District",
        "name_te": "ఏలూరు జిల్లా",
        "bbox": [80.92, 16.55, 81.55, 17.30],
    },
    {
        "code": "AP-GNT",
        "lgd_code": "506",
        "name": "Guntur District",
        "name_te": "గుంటూరు జిల్లా",
        "bbox": [80.1, 16.0, 80.7, 16.6],
    },
    {
        "code": "AP-KKD",
        "lgd_code": "746",
        "name": "Kakinada District",
        "name_te": "కాకినాడ జిల్లా",
        "bbox": [81.95, 16.85, 82.55, 17.40],
    },
    {
        "code": "AP-KRS",
        "lgd_code": "510",
        "name": "Krishna District",
        "name_te": "కృష్ణా జిల్లా",
        "bbox": [80.85, 15.85, 81.40, 16.42],
    },
    {
        "code": "AP-KNL",
        "lgd_code": "511",
        "name": "Kurnool District",
        "name_te": "కర్నూలు జిల్లా",
        "bbox": [77.00, 15.15, 78.00, 16.00],
    },
    {
        "code": "AP-MKP",
        "lgd_code": None,
        "name": "Markapuram District",
        "name_te": "మార్కాపురం జిల్లా",
        "bbox": [78.90, 15.25, 79.65, 16.05],
    },
    {
        "code": "AP-NDL",
        "lgd_code": "755",
        "name": "Nandyal District",
        "name_te": "నంద్యాల జిల్లా",
        "bbox": [78.00, 15.05, 78.90, 16.05],
    },
    {
        "code": "AP-NTR",
        "lgd_code": "749",
        "name": "NTR District (Vijayawada)",
        "name_te": "ఎన్టీఆర్ జిల్లా",
        "bbox": [80.3, 16.4, 80.9, 17.0],
    },
    {
        "code": "AP-PLN",
        "lgd_code": "751",
        "name": "Palnadu District",
        "name_te": "పల్నాడు జిల్లా",
        "bbox": [79.40, 16.05, 80.08, 16.70],
    },
    {
        "code": "AP-PVM",
        "lgd_code": "743",
        "name": "Parvathipuram Manyam District",
        "name_te": "పార్వతీపురం మన్యం జిల్లా",
        "bbox": [83.10, 18.55, 83.85, 19.15],
    },
    {
        "code": "AP-PLV",
        "lgd_code": None,
        "name": "Polavaram District",
        "name_te": "పోలవరం జిల్లా",
        "bbox": [81.15, 17.35, 82.15, 17.95],
    },
    {
        "code": "AP-PKM",
        "lgd_code": "517",
        "name": "Prakasam District",
        "name_te": "ప్రకాశం జిల్లా",
        "bbox": [79.65, 15.10, 80.25, 15.85],
    },
    {
        "code": "AP-NLR",
        "lgd_code": "515",
        "name": "Sri Potti Sriramulu Nellore District",
        "name_te": "శ్రీ పొట్టి శ్రీరాములు నెల్లూరు జిల్లా",
        "bbox": [79.45, 14.15, 80.20, 15.10],
    },
    {
        "code": "AP-SSS",
        "lgd_code": "754",
        "name": "Sri Sathya Sai District",
        "name_te": "శ్రీ సత్యసాయి జిల్లా",
        "bbox": [77.25, 13.65, 78.30, 14.35],
    },
    {
        "code": "AP-SKL",
        "lgd_code": "519",
        "name": "Srikakulam District",
        "name_te": "శ్రీకాకుళం జిల్లా",
        "bbox": [83.65, 18.15, 84.75, 19.10],
    },
    {
        "code": "AP-TPT",
        "lgd_code": "752",
        "name": "Tirupati District",
        "name_te": "తిరుపతి జిల్లా",
        "bbox": [79.25, 13.35, 80.15, 14.15],
    },
    {
        "code": "AP-VSP",
        "lgd_code": "520",
        "name": "Visakhapatnam District",
        "name_te": "విశాఖపట్నం జిల్లా",
        "bbox": [83.0, 17.5, 83.5, 18.0],
    },
    {
        "code": "AP-VZM",
        "lgd_code": "521",
        "name": "Vizianagaram District",
        "name_te": "విజయనగరం జిల్లా",
        "bbox": [83.15, 17.95, 83.70, 18.55],
    },
    {
        "code": "AP-WGD",
        "lgd_code": "523",
        "name": "West Godavari District",
        "name_te": "పశ్చిమ గోదావరి జిల్లా",
        "bbox": [81.35, 16.35, 81.80, 16.85],
    },
    {
        "code": "AP-YSR",
        "lgd_code": "504",
        "name": "YSR Kadapa District",
        "name_te": "వైఎస్‌ఆర్ కడప జిల్లా",
        "bbox": [78.25, 14.30, 79.35, 15.10],
    },
]


AP_LOCAL_BODIES: list[tuple[str, str, str, str, str]] = [
    # Format: (code, parent_code, level, name, name_te)
    # 1. Municipal Corporations & Municipalities / Nagar Panchayats
    ("AP-ANP-NPM", "AP-ANP", "MUNICIPALITY", "Narsipatnam Municipality", "నర్సీపట్నం పురపాలక సంఘం"),
    ("AP-ANP-YLM", "AP-ANP", "MUNICIPALITY", "Yelamanchili Municipality", "యలమంచిలి పురపాలక సంఘం"),
    (
        "AP-ATP-MC",
        "AP-ATP",
        "MUNICIPAL_CORPORATION",
        "Ananthapuramu Municipal Corporation",
        "అనంతపురం నగరపాలక సంస్థ",
    ),
    ("AP-ATP-GTK", "AP-ATP", "MUNICIPALITY", "Guntakal Municipality", "గుంతకల్ పురపాలక సంఘం"),
    ("AP-ATP-TDP", "AP-ATP", "MUNICIPALITY", "Tadipatri Municipality", "తాడిపత్రి పురపాలక సంఘం"),
    ("AP-ANM-RYC", "AP-ANM", "MUNICIPALITY", "Rayachoti Municipality", "రాయచోటి పురపాలక సంఘం"),
    ("AP-ANM-MDP", "AP-ANM", "MUNICIPALITY", "Madanapalle Municipality", "మదనపల్లె పురపాలక సంఘం"),
    ("AP-ANM-RJP", "AP-ANM", "MUNICIPALITY", "Rajampet Municipality", "రాజంపేట పురపాలక సంఘం"),
    ("AP-BPT-MUN", "AP-BPT", "MUNICIPALITY", "Bapatla Municipality", "బాపట్ల పురపాలక సంఘం"),
    ("AP-BPT-CRL", "AP-BPT", "MUNICIPALITY", "Chirala Municipality", "చీరాల పురపాలక సంఘం"),
    ("AP-BPT-RPL", "AP-BPT", "MUNICIPALITY", "Repalle Municipality", "రేపల్లె పురపాలక సంఘం"),
    (
        "AP-CTR-MC",
        "AP-CTR",
        "MUNICIPAL_CORPORATION",
        "Chittoor Municipal Corporation",
        "చిత్తూరు నగరపాలక సంస్థ",
    ),
    ("AP-CTR-PLM", "AP-CTR", "MUNICIPALITY", "Palamaner Municipality", "పలమనేరు పురపాలక సంఘం"),
    ("AP-CTR-KPM", "AP-CTR", "MUNICIPALITY", "Kuppam Municipality", "కుప్పం పురపాలక సంఘం"),
    ("AP-KNS-AMP", "AP-KNS", "MUNICIPALITY", "Amalapuram Municipality", "అమలాపురం పురపాలక సంఘం"),
    (
        "AP-KNS-RCP",
        "AP-KNS",
        "MUNICIPALITY",
        "Ramachandrapuram Municipality",
        "రామచంద్రపురం పురపాలక సంఘం",
    ),
    ("AP-KNS-MDP", "AP-KNS", "MUNICIPALITY", "Mandapeta Municipality", "మండపేట పురపాలక సంఘం"),
    (
        "AP-EGD-RMC",
        "AP-EGD",
        "MUNICIPAL_CORPORATION",
        "Rajamahendravaram Municipal Corporation",
        "రాజమహేంద్రవరం నగరపాలక సంస్థ",
    ),
    ("AP-EGD-KVR", "AP-EGD", "MUNICIPALITY", "Kovvur Municipality", "కొవ్వూరు పురపాలక సంఘం"),
    ("AP-EGD-NDV", "AP-EGD", "MUNICIPALITY", "Nidadavole Municipality", "నిడదవోలు పురపాలక సంఘం"),
    (
        "AP-ELR-EMC",
        "AP-ELR",
        "MUNICIPAL_CORPORATION",
        "Eluru Municipal Corporation",
        "ఏలూరు నగరపాలక సంస్థ",
    ),
    (
        "AP-ELR-JRG",
        "AP-ELR",
        "MUNICIPALITY",
        "Jangareddygudem Municipality",
        "జంగారెడ్డిగూడెం పురపాలక సంఘం",
    ),
    ("AP-ELR-NZD", "AP-ELR", "MUNICIPALITY", "Nuzvid Municipality", "నూజివీడు పురపాలక సంఘం"),
    (
        "AP-GNT-GMC",
        "AP-GNT",
        "MUNICIPAL_CORPORATION",
        "Guntur Municipal Corporation",
        "గుంటూరు నగరపాలక సంస్థ",
    ),
    ("AP-GNT-TNL", "AP-GNT", "MUNICIPALITY", "Tenali Municipality", "తెనాలి పురపాలక సంఘం"),
    (
        "AP-GNT-MTMC",
        "AP-GNT",
        "MUNICIPAL_CORPORATION",
        "Mangalagiri-Tadepalli Municipal Corporation",
        "మంగళగిరి-తాడేపల్లి నగరపాలక సంస్థ",
    ),
    ("AP-GNT-PNR", "AP-GNT", "MUNICIPALITY", "Ponnur Municipality", "పొన్నూరు పురపాలక సంఘం"),
    (
        "AP-KKD-KMC",
        "AP-KKD",
        "MUNICIPAL_CORPORATION",
        "Kakinada Municipal Corporation",
        "కాకినాడ నగరపాలక సంస్థ",
    ),
    ("AP-KKD-PDP", "AP-KKD", "MUNICIPALITY", "Peddapuram Municipality", "పెద్దాపురం పురపాలక సంఘం"),
    ("AP-KKD-PTH", "AP-KKD", "MUNICIPALITY", "Pithapuram Municipality", "పిఠాపురం పురపాలక సంఘం"),
    ("AP-KKD-TNI", "AP-KKD", "MUNICIPALITY", "Tuni Municipality", "తుని పురపాలక సంఘం"),
    (
        "AP-KRS-MMC",
        "AP-KRS",
        "MUNICIPAL_CORPORATION",
        "Machilipatnam Municipal Corporation",
        "మచిలీపట్నం నగరపాలక సంస్థ",
    ),
    ("AP-KRS-GDV", "AP-KRS", "MUNICIPALITY", "Gudivada Municipality", "గుడివాడ పురపాలక సంఘం"),
    ("AP-KRS-VYR", "AP-KRS", "MUNICIPALITY", "Vuyyuru Nagar Panchayat", "ఉయ్యూరు నగర పంచాయతీ"),
    (
        "AP-KNL-KMC",
        "AP-KNL",
        "MUNICIPAL_CORPORATION",
        "Kurnool Municipal Corporation",
        "కర్నూలు నగరపాలక సంస్థ",
    ),
    ("AP-KNL-ADN", "AP-KNL", "MUNICIPALITY", "Adoni Municipality", "ఆదోని పురపాలక సంఘం"),
    ("AP-KNL-YMG", "AP-KNL", "MUNICIPALITY", "Yemmiganur Municipality", "ఎమ్మిగనూరు పురపాలక సంఘం"),
    ("AP-MKP-MUN", "AP-MKP", "MUNICIPALITY", "Markapuram Municipality", "మార్కాపురం పురపాలక సంఘం"),
    ("AP-MKP-KNG", "AP-MKP", "MUNICIPALITY", "Kanigiri Municipality", "కనిగిరి పురపాలక సంఘం"),
    ("AP-MKP-GDL", "AP-MKP", "MUNICIPALITY", "Giddalur Nagar Panchayat", "గిద్దలూరు నగర పంచాయతీ"),
    ("AP-NDL-MUN", "AP-NDL", "MUNICIPALITY", "Nandyal Municipality", "నంద్యాల పురపాలక సంఘం"),
    ("AP-NDL-DHN", "AP-NDL", "MUNICIPALITY", "Dhone Municipality", "డోన్ పురపాలక సంఘం"),
    ("AP-NDL-NDK", "AP-NDL", "MUNICIPALITY", "Nandikotkur Municipality", "నందికొట్కూరు పురపాలక సంఘం"),
    (
        "AP-NTR-VMC",
        "AP-NTR",
        "MUNICIPAL_CORPORATION",
        "Vijayawada Municipal Corporation",
        "విజయవాడ నగరపాలక సంస్థ",
    ),
    ("AP-NTR-JGP", "AP-NTR", "MUNICIPALITY", "Jaggaiahpet Municipality", "జగ్గయ్యపేట పురపాలక సంఘం"),
    ("AP-NTR-KDP", "AP-NTR", "MUNICIPALITY", "Kondapalli Municipality", "కొండపల్లి పురపాలక సంఘం"),
    ("AP-NTR-NDG", "AP-NTR", "MUNICIPALITY", "Nandigama Nagar Panchayat", "నందిగామ నగర పంచాయతీ"),
    ("AP-PLN-NRS", "AP-PLN", "MUNICIPALITY", "Narasaraopet Municipality", "నరసరావుపేట పురపాలక సంఘం"),
    ("AP-PLN-CKP", "AP-PLN", "MUNICIPALITY", "Chilakaluripet Municipality", "చిలకలూరిపేట పురపాలక సంఘం"),
    ("AP-PLN-STP", "AP-PLN", "MUNICIPALITY", "Sattenapalli Municipality", "సత్తెనపల్లి పురపాలక సంఘం"),
    ("AP-PLN-PDG", "AP-PLN", "MUNICIPALITY", "Piduguralla Municipality", "పిడుగురాళ్ళ పురపాలక సంఘం"),
    ("AP-PVM-MUN", "AP-PVM", "MUNICIPALITY", "Parvathipuram Municipality", "పార్వతీపురం పురపాలక సంఘం"),
    ("AP-PVM-SLR", "AP-PVM", "MUNICIPALITY", "Salur Municipality", "సాలూరు పురపాలక సంఘం"),
    (
        "AP-PKM-OMC",
        "AP-PKM",
        "MUNICIPAL_CORPORATION",
        "Ongole Municipal Corporation",
        "ఒంగోలు నగరపాలక సంస్థ",
    ),
    ("AP-PKM-CMK", "AP-PKM", "MUNICIPALITY", "Chimakurthy Municipality", "చీమకుర్తి పురపాలక సంఘం"),
    ("AP-PKM-DRS", "AP-PKM", "MUNICIPALITY", "Darsi Nagar Panchayat", "దర్శి నగర పంచాయతీ"),
    (
        "AP-NLR-NMC",
        "AP-NLR",
        "MUNICIPAL_CORPORATION",
        "Nellore Municipal Corporation",
        "నెల్లూరు నగరపాలక సంస్థ",
    ),
    ("AP-NLR-KVL", "AP-NLR", "MUNICIPALITY", "Kavali Municipality", "కావలి పురపాలక సంఘం"),
    (
        "AP-NLR-ATM",
        "AP-NLR",
        "MUNICIPALITY",
        "Atmakur Municipality (Nellore)",
        "ఆత్మకూరు పురపాలక సంఘం",
    ),
    ("AP-SSS-PTP", "AP-SSS", "MUNICIPALITY", "Puttaparthi Nagar Panchayat", "పుట్టపర్తి నగర పంచాయతీ"),
    ("AP-SSS-HDP", "AP-SSS", "MUNICIPALITY", "Hindupur Municipality", "హిందూపురం పురపాలక సంఘం"),
    ("AP-SSS-DRM", "AP-SSS", "MUNICIPALITY", "Dharmavaram Municipality", "ధర్మవరం పురపాలక సంఘం"),
    ("AP-SSS-KDR", "AP-SSS", "MUNICIPALITY", "Kadiri Municipality", "కదిరి పురపాలక సంఘం"),
    (
        "AP-SKL-SMC",
        "AP-SKL",
        "MUNICIPAL_CORPORATION",
        "Srikakulam Municipal Corporation",
        "శ్రీకాకుళం నగరపాలక సంస్థ",
    ),
    ("AP-SKL-AMD", "AP-SKL", "MUNICIPALITY", "Amadalavalasa Municipality", "ఆమదాలవలస పురపాలక సంఘం"),
    (
        "AP-SKL-PLS",
        "AP-SKL",
        "MUNICIPALITY",
        "Palasa-Kasibugga Municipality",
        "పలాస-కాశీబుగ్గ పురపాలక సంఘం",
    ),
    (
        "AP-TPT-TMC",
        "AP-TPT",
        "MUNICIPAL_CORPORATION",
        "Tirupati Municipal Corporation",
        "తిరుపతి నగరపాలక సంస్థ",
    ),
    ("AP-TPT-GDR", "AP-TPT", "MUNICIPALITY", "Gudur Municipality", "గూడూరు పురపాలక సంఘం"),
    ("AP-TPT-SKH", "AP-TPT", "MUNICIPALITY", "Srikalahasti Municipality", "శ్రీకాళహస్తి పురపాలక సంఘం"),
    (
        "AP-VSP-GVMC",
        "AP-VSP",
        "MUNICIPAL_CORPORATION",
        "Greater Visakhapatnam Municipal Corporation (GVMC)",
        "విశాఖపట్నం నగరపాలక సంస్థ",
    ),
    (
        "AP-VSP-BML",
        "AP-VSP",
        "MUNICIPALITY",
        "Bheemunipatnam Municipality Zone (GVMC)",
        "భీమునిపట్నం జోన్",
    ),
    (
        "AP-VZM-MC",
        "AP-VZM",
        "MUNICIPAL_CORPORATION",
        "Vizianagaram Municipal Corporation",
        "విజయనగరం నగరపాలక సంస్థ",
    ),
    ("AP-VZM-BBL", "AP-VZM", "MUNICIPALITY", "Bobbili Municipality", "బొబ్బిలి పురపాలక సంఘం"),
    ("AP-VZM-RJM", "AP-VZM", "MUNICIPALITY", "Rajam Municipality", "రాజాం పురపాలక సంఘం"),
    ("AP-WGD-BVM", "AP-WGD", "MUNICIPALITY", "Bhimavaram Municipality", "భీమవరం పురపాలక సంఘం"),
    (
        "AP-WGD-TPG",
        "AP-WGD",
        "MUNICIPALITY",
        "Tadepalligudem Municipality",
        "తాడేపల్లిగూడెం పురపాలక సంఘం",
    ),
    ("AP-WGD-TNK", "AP-WGD", "MUNICIPALITY", "Tanuku Municipality", "తణుకు పురపాలక సంఘం"),
    ("AP-WGD-PLK", "AP-WGD", "MUNICIPALITY", "Palakollu Municipality", "పాలకొల్లు పురపాలక సంఘం"),
    (
        "AP-YSR-KMC",
        "AP-YSR",
        "MUNICIPAL_CORPORATION",
        "Kadapa Municipal Corporation",
        "కడప నగరపాలక సంస్థ",
    ),
    ("AP-YSR-PDT", "AP-YSR", "MUNICIPALITY", "Proddatur Municipality", "ప్రొద్దుటూరు పురపాలక సంఘం"),
    ("AP-YSR-PVD", "AP-YSR", "MUNICIPALITY", "Pulivendula Municipality", "పులివెందుల పురపాలక సంఘం"),
    # 2. Mandals (MANDAL) across all 28 Districts
    ("AP-ASR-M1", "AP-ASR", "MANDAL", "Paderu Mandal", "పాడేరు మండలం"),
    ("AP-ASR-M2", "AP-ASR", "MANDAL", "Araku Valley Mandal", "అరకులోయ మండలం"),
    ("AP-ANP-M1", "AP-ANP", "MANDAL", "Anakapalli Mandal", "అనకాపల్లి మండలం"),
    ("AP-ANP-M2", "AP-ANP", "MANDAL", "Kasimkota Mandal", "కాసింకోట మండలం"),
    ("AP-ATP-M1", "AP-ATP", "MANDAL", "Anantapur Rural Mandal", "అనంతపురం గ్రామీణ మండలం"),
    ("AP-ATP-M2", "AP-ATP", "MANDAL", "Gooty Mandal", "గుత్తి మండలం"),
    ("AP-ANM-M1", "AP-ANM", "MANDAL", "Rayachoti Mandal", "రాయచోటి మండలం"),
    ("AP-ANM-M2", "AP-ANM", "MANDAL", "Madanapalle Mandal", "మదనపల్లె మండలం"),
    ("AP-BPT-M1", "AP-BPT", "MANDAL", "Bapatla Mandal", "బాపట్ల మండలం"),
    ("AP-BPT-M2", "AP-BPT", "MANDAL", "Addanki Mandal", "అద్దంకి మండలం"),
    ("AP-CTR-M1", "AP-CTR", "MANDAL", "Chittoor Rural Mandal", "చిత్తూరు గ్రామీణ మండలం"),
    ("AP-CTR-M2", "AP-CTR", "MANDAL", "Kuppam Mandal", "కుప్పం మండలం"),
    ("AP-KNS-M1", "AP-KNS", "MANDAL", "Amalapuram Mandal", "అమలాపురం మండలం"),
    ("AP-KNS-M2", "AP-KNS", "MANDAL", "Razole Mandal", "రాజోలు మండలం"),
    ("AP-EGD-M1", "AP-EGD", "MANDAL", "Rajahmundry Rural Mandal", "రాజమండ్రి గ్రామీణ మండలం"),
    ("AP-EGD-M2", "AP-EGD", "MANDAL", "Kadiam Mandal", "కడియం మండలం"),
    ("AP-ELR-M1", "AP-ELR", "MANDAL", "Eluru Rural Mandal", "ఏలూరు గ్రామీణ మండలం"),
    ("AP-ELR-M2", "AP-ELR", "MANDAL", "Denduluru Mandal", "దెందులూరు మండలం"),
    ("AP-GNT-M1", "AP-GNT", "MANDAL", "Pedakakani Mandal", "పెదకాకాని మండలం"),
    ("AP-GNT-M2", "AP-GNT", "MANDAL", "Chebrolu Mandal", "చేబ్రోలు మండలం"),
    ("AP-KKD-M1", "AP-KKD", "MANDAL", "Kakinada Rural Mandal", "కాకినాడ గ్రామీణ మండలం"),
    ("AP-KKD-M2", "AP-KKD", "MANDAL", "Pithapuram Mandal", "పిఠాపురం మండలం"),
    ("AP-KRS-M1", "AP-KRS", "MANDAL", "Machilipatnam Mandal", "మచిలీపట్నం మండలం"),
    ("AP-KRS-M2", "AP-KRS", "MANDAL", "Avanigadda Mandal", "అవనిగడ్డ మండలం"),
    ("AP-KNL-M1", "AP-KNL", "MANDAL", "Kurnool Rural Mandal", "కర్నూలు గ్రామీణ మండలం"),
    ("AP-KNL-M2", "AP-KNL", "MANDAL", "Kodumur Mandal", "కోడుమూరు మండలం"),
    ("AP-MKP-M1", "AP-MKP", "MANDAL", "Markapuram Mandal", "మార్కాపురం మండలం"),
    ("AP-MKP-M2", "AP-MKP", "MANDAL", "Podili Mandal", "పొదిలి మండలం"),
    ("AP-NDL-M1", "AP-NDL", "MANDAL", "Nandyal Rural Mandal", "నంద్యాల గ్రామీణ మండలం"),
    ("AP-NDL-M2", "AP-NDL", "MANDAL", "Banaganapalle Mandal", "బనగానపల్లె మండలం"),
    ("AP-NTR-M1", "AP-NTR", "MANDAL", "Vijayawada Rural Mandal", "విజయవాడ గ్రామీణ మండలం"),
    ("AP-NTR-M2", "AP-NTR", "MANDAL", "Mylavaram Mandal", "మైలవరం మండలం"),
    ("AP-PLN-M1", "AP-PLN", "MANDAL", "Narasaraopet Mandal", "నరసరావుపేట మండలం"),
    ("AP-PLN-M2", "AP-PLN", "MANDAL", "Gurazala Mandal", "గురజాల మండలం"),
    ("AP-PVM-M1", "AP-PVM", "MANDAL", "Parvathipuram Mandal", "పార్వతీపురం మండలం"),
    ("AP-PVM-M2", "AP-PVM", "MANDAL", "Kurupam Mandal", "కురుపాం మండలం"),
    ("AP-PLV-M1", "AP-PLV", "MANDAL", "Rampachodavaram Mandal", "రంపచోడవరం మండలం"),
    ("AP-PLV-M2", "AP-PLV", "MANDAL", "Polavaram Mandal", "పోలవరం మండలం"),
    ("AP-PKM-M1", "AP-PKM", "MANDAL", "Ongole Rural Mandal", "ఒంగోలు గ్రామీణ మండలం"),
    ("AP-PKM-M2", "AP-PKM", "MANDAL", "Kandukur Mandal", "కందుకూరు మండలం"),
    ("AP-NLR-M1", "AP-NLR", "MANDAL", "Nellore Rural Mandal", "నెల్లూరు గ్రామీణ మండలం"),
    ("AP-NLR-M2", "AP-NLR", "MANDAL", "Kovur Mandal", "కోవూరు మండలం"),
    ("AP-SSS-M1", "AP-SSS", "MANDAL", "Puttaparthi Mandal", "పుట్టపర్తి మండలం"),
    ("AP-SSS-M2", "AP-SSS", "MANDAL", "Penukonda Mandal", "పెనుకొండ మండలం"),
    ("AP-SKL-M1", "AP-SKL", "MANDAL", "Srikakulam Rural Mandal", "శ్రీకాకుళం గ్రామీణ మండలం"),
    ("AP-SKL-M2", "AP-SKL", "MANDAL", "Tekkali Mandal", "టెక్కలి మండలం"),
    ("AP-TPT-M1", "AP-TPT", "MANDAL", "Tirupati Rural Mandal", "తిరుపతి గ్రామీణ మండలం"),
    ("AP-TPT-M2", "AP-TPT", "MANDAL", "Chandragiri Mandal", "చంద్రగిరి మండలం"),
    ("AP-VSP-M1", "AP-VSP", "MANDAL", "Anandapuram Mandal", "ఆనందపురం మండలం"),
    ("AP-VSP-M2", "AP-VSP", "MANDAL", "Pendurthi Mandal", "పెందుర్తి మండలం"),
    ("AP-VZM-M1", "AP-VZM", "MANDAL", "Vizianagaram Rural Mandal", "విజయనగరం గ్రామీణ మండలం"),
    ("AP-VZM-M2", "AP-VZM", "MANDAL", "Bhogapuram Mandal", "భోగాపురం మండలం"),
    ("AP-WGD-M1", "AP-WGD", "MANDAL", "Bhimavaram Mandal", "భీమవరం మండలం"),
    ("AP-WGD-M2", "AP-WGD", "MANDAL", "Undi Mandal", "ఉండి మండలం"),
    ("AP-YSR-M1", "AP-YSR", "MANDAL", "Kadapa Mandal", "కడప మండలం"),
    ("AP-YSR-M2", "AP-YSR", "MANDAL", "Kamalapuram Mandal", "కమలాపురం మండలం"),
    # 3. Gram Panchayats (GRAM_PANCHAYAT) under Mandals across all 28 Districts
    ("AP-ASR-GP1", "AP-ASR-M1", "GRAM_PANCHAYAT", "Paderu Gram Panchayat", "పాడేరు గ్రామ పంచాయతీ"),
    ("AP-ASR-GP2", "AP-ASR-M2", "GRAM_PANCHAYAT", "Araku Gram Panchayat", "అరకు గ్రామ పంచాయతీ"),
    ("AP-ANP-GP1", "AP-ANP-M2", "GRAM_PANCHAYAT", "Kasimkota Gram Panchayat", "కాసింకోట గ్రామ పంచాయతీ"),
    ("AP-ANP-GP2", "AP-ANP-M1", "GRAM_PANCHAYAT", "Thummapala Gram Panchayat", "తుమ్మపాల గ్రామ పంచాయతీ"),
    ("AP-ATP-GP1", "AP-ATP-M1", "GRAM_PANCHAYAT", "Rapthadu Gram Panchayat", "రాప్తాడు గ్రామ పంచాయతీ"),
    ("AP-ATP-GP2", "AP-ATP-M2", "GRAM_PANCHAYAT", "Pamidi Rural Gram Panchayat", "పామిడి గ్రామ పంచాయతీ"),
    (
        "AP-ANM-GP1",
        "AP-ANM-M1",
        "GRAM_PANCHAYAT",
        "Lakkireddipalli Gram Panchayat",
        "లక్కిరెడ్డిపల్లె గ్రామ పంచాయతీ",
    ),
    ("AP-ANM-GP2", "AP-ANM-M2", "GRAM_PANCHAYAT", "Kalikiri Gram Panchayat", "కలికిరి గ్రామ పంచాయతీ"),
    ("AP-BPT-GP1", "AP-BPT-M1", "GRAM_PANCHAYAT", "Karlapalem Gram Panchayat", "కర్లపాలెం గ్రామ పంచాయతీ"),
    ("AP-BPT-GP2", "AP-BPT-M2", "GRAM_PANCHAYAT", "Medarametla Gram Panchayat", "మేదరమెట్ల గ్రామ పంచాయతీ"),
    ("AP-CTR-GP1", "AP-CTR-M1", "GRAM_PANCHAYAT", "Irala Gram Panchayat", "ఐరాల గ్రామ పంచాయతీ"),
    ("AP-CTR-GP2", "AP-CTR-M2", "GRAM_PANCHAYAT", "Gudipala Gram Panchayat", "గుడిపాల గ్రామ పంచాయతీ"),
    (
        "AP-KNS-GP1",
        "AP-KNS-M1",
        "GRAM_PANCHAYAT",
        "Ravulapalem Gram Panchayat",
        "రావులపాలెం గ్రామ పంచాయతీ",
    ),
    (
        "AP-KNS-GP2",
        "AP-KNS-M2",
        "GRAM_PANCHAYAT",
        "Sakhinetipalli Gram Panchayat",
        "సఖినేటిపల్లి గ్రామ పంచాయతీ",
    ),
    ("AP-EGD-GP1", "AP-EGD-M2", "GRAM_PANCHAYAT", "Kadiam Gram Panchayat", "కడియం గ్రామ పంచాయతీ"),
    (
        "AP-EGD-GP2",
        "AP-EGD-M1",
        "GRAM_PANCHAYAT",
        "Dowleswaram Gram Panchayat",
        "ధవళేశ్వరం గ్రామ పంచాయతీ",
    ),
    ("AP-ELR-GP1", "AP-ELR-M2", "GRAM_PANCHAYAT", "Denduluru Gram Panchayat", "దెందులూరు గ్రామ పంచాయతీ"),
    ("AP-ELR-GP2", "AP-ELR-M1", "GRAM_PANCHAYAT", "Satrampadu Gram Panchayat", "సత్రంపాడు గ్రామ పంచాయతీ"),
    ("AP-GNT-GP1", "AP-GNT-M1", "GRAM_PANCHAYAT", "Pedakakani Gram Panchayat", "పెదకాకాని గ్రామ పంచాయతీ"),
    ("AP-GNT-GP2", "AP-GNT-M2", "GRAM_PANCHAYAT", "Chebrolu Gram Panchayat", "చేబ్రోలు గ్రామ పంచాయతీ"),
    ("AP-KKD-GP1", "AP-KKD-M1", "GRAM_PANCHAYAT", "Vakalapudi Gram Panchayat", "వాకలపూడి గ్రామ పంచాయతీ"),
    ("AP-KKD-GP2", "AP-KKD-M2", "GRAM_PANCHAYAT", "Gollaprolu Gram Panchayat", "గొల్లప్రోలు గ్రామ పంచాయతీ"),
    ("AP-KRS-GP1", "AP-KRS-M2", "GRAM_PANCHAYAT", "Avanigadda Gram Panchayat", "అవనిగడ్డ గ్రామ పంచాయతీ"),
    ("AP-KRS-GP2", "AP-KRS-M1", "GRAM_PANCHAYAT", "Kankipadu Gram Panchayat", "కంకిపాడు గ్రామ పంచాయతీ"),
    ("AP-KNL-GP1", "AP-KNL-M2", "GRAM_PANCHAYAT", "Kodumur Gram Panchayat", "కోడుమూరు గ్రామ పంచాయతీ"),
    ("AP-KNL-GP2", "AP-KNL-M1", "GRAM_PANCHAYAT", "Orvakal Gram Panchayat", "ఓర్వకల్ గ్రామ పంచాయతీ"),
    ("AP-MKP-GP1", "AP-MKP-M2", "GRAM_PANCHAYAT", "Podili Gram Panchayat", "పొదిలి గ్రామ పంచాయతీ"),
    ("AP-MKP-GP2", "AP-MKP-M1", "GRAM_PANCHAYAT", "Tarlupadu Gram Panchayat", "తర్లుపాడు గ్రామ పంచాయతీ"),
    (
        "AP-NDL-GP1",
        "AP-NDL-M2",
        "GRAM_PANCHAYAT",
        "Banaganapalle Gram Panchayat",
        "బనగానపల్లె గ్రామ పంచాయతీ",
    ),
    ("AP-NDL-GP2", "AP-NDL-M1", "GRAM_PANCHAYAT", "Mahanandi Gram Panchayat", "మహానంది గ్రామ పంచాయతీ"),
    ("AP-NTR-GP1", "AP-NTR-M1", "GRAM_PANCHAYAT", "Gollapudi Gram Panchayat", "గొల్లపూడి గ్రామ పంచాయతీ"),
    ("AP-NTR-GP2", "AP-NTR-M1", "GRAM_PANCHAYAT", "Nunna Gram Panchayat", "నున్నా గ్రామ పంచాయతీ"),
    ("AP-PLN-GP1", "AP-PLN-M2", "GRAM_PANCHAYAT", "Gurazala Gram Panchayat", "గురజాల గ్రామ పంచాయతీ"),
    ("AP-PLN-GP2", "AP-PLN-M1", "GRAM_PANCHAYAT", "Amaravati Gram Panchayat", "అమరావతి గ్రామ పంచాయతీ"),
    ("AP-PVM-GP1", "AP-PVM-M2", "GRAM_PANCHAYAT", "Kurupam Gram Panchayat", "కురుపాం గ్రామ పంచాయతీ"),
    ("AP-PVM-GP2", "AP-PVM-M1", "GRAM_PANCHAYAT", "Komarada Gram Panchayat", "కొమరాడ గ్రామ పంచాయతీ"),
    (
        "AP-PLV-GP1",
        "AP-PLV-M1",
        "GRAM_PANCHAYAT",
        "Rampachodavaram Gram Panchayat",
        "రంపచోడవరం గ్రామ పంచాయతీ",
    ),
    ("AP-PLV-GP2", "AP-PLV-M2", "GRAM_PANCHAYAT", "Polavaram Gram Panchayat", "పోలవరం గ్రామ పంచాయతీ"),
    ("AP-PKM-GP1", "AP-PKM-M1", "GRAM_PANCHAYAT", "Tangutur Gram Panchayat", "టంగుటూరు గ్రామ పంచాయతీ"),
    (
        "AP-PKM-GP2",
        "AP-PKM-M2",
        "GRAM_PANCHAYAT",
        "Singarayakonda Gram Panchayat",
        "సింగరాయకొండ గ్రామ పంచాయతీ",
    ),
    ("AP-NLR-GP1", "AP-NLR-M2", "GRAM_PANCHAYAT", "Kovur Gram Panchayat", "కోవూరు గ్రామ పంచాయతీ"),
    (
        "AP-NLR-GP2",
        "AP-NLR-M1",
        "GRAM_PANCHAYAT",
        "Indukurpet Gram Panchayat",
        "ఇందుకూరుపేట గ్రామ పంచాయతీ",
    ),
    ("AP-SSS-GP1", "AP-SSS-M2", "GRAM_PANCHAYAT", "Penukonda Gram Panchayat", "పెనుకొండ గ్రామ పంచాయతీ"),
    (
        "AP-SSS-GP2",
        "AP-SSS-M1",
        "GRAM_PANCHAYAT",
        "Bukkapatnam Gram Panchayat",
        "బుక్కపట్నం గ్రామ పంచాయతీ",
    ),
    ("AP-SKL-GP1", "AP-SKL-M2", "GRAM_PANCHAYAT", "Tekkali Gram Panchayat", "టెక్కలి గ్రామ పంచాయతీ"),
    ("AP-SKL-GP2", "AP-SKL-M1", "GRAM_PANCHAYAT", "Etcherla Gram Panchayat", "ఎచ్చెర్ల గ్రామ పంచాయతీ"),
    ("AP-TPT-GP1", "AP-TPT-M2", "GRAM_PANCHAYAT", "Chandragiri Gram Panchayat", "చంద్రగిరి గ్రామ పంచాయతీ"),
    ("AP-TPT-GP2", "AP-TPT-M1", "GRAM_PANCHAYAT", "Renigunta Gram Panchayat", "రేణిగుంట గ్రామ పంచాయతీ"),
    (
        "AP-VSP-GP1",
        "AP-VSP-M1",
        "GRAM_PANCHAYAT",
        "Anandapuram Gram Panchayat",
        "ఆనందపురం గ్రామ పంచాయతీ",
    ),
    (
        "AP-VSP-GP2",
        "AP-VSP-M2",
        "GRAM_PANCHAYAT",
        "Sabbavaram Border Gram Panchayat",
        "పెందుర్తి గ్రామ పంచాయతీ",
    ),
    ("AP-VZM-GP1", "AP-VZM-M2", "GRAM_PANCHAYAT", "Bhogapuram Gram Panchayat", "భోగాపురం గ్రామ పంచాయతీ"),
    ("AP-VZM-GP2", "AP-VZM-M1", "GRAM_PANCHAYAT", "Denkada Gram Panchayat", "డెంకాడ గ్రామ పంచాయతీ"),
    ("AP-WGD-GP1", "AP-WGD-M2", "GRAM_PANCHAYAT", "Undi Gram Panchayat", "ఉండి గ్రామ పంచాయతీ"),
    (
        "AP-WGD-GP2",
        "AP-WGD-M1",
        "GRAM_PANCHAYAT",
        "Veeravasaram Gram Panchayat",
        "వీరవాసరం గ్రామ పంచాయతీ",
    ),
    (
        "AP-YSR-GP1",
        "AP-YSR-M2",
        "GRAM_PANCHAYAT",
        "Kamalapuram Gram Panchayat",
        "కమలాపురం గ్రామ పంచాయతీ",
    ),
    ("AP-YSR-GP2", "AP-YSR-M1", "GRAM_PANCHAYAT", "Vempalle Gram Panchayat", "వేంపల్లె గ్రామ పంచాయతీ"),
    # 4. Representative Ward & Village Secretariats (WARD_SECRETARIAT) across Districts
    (
        "AP-ASR-VS1",
        "AP-ASR-GP1",
        "WARD_SECRETARIAT",
        "Paderu Village Secretariat-01",
        "పాడేరు గ్రామ సచివాలయం-01",
    ),
    (
        "AP-ANP-WS1",
        "AP-ANP-NPM",
        "WARD_SECRETARIAT",
        "Narsipatnam Ward Secretariat-01",
        "నర్సీపట్నం వార్డు సచివాలయం-01",
    ),
    (
        "AP-ATP-WS1",
        "AP-ATP-MC",
        "WARD_SECRETARIAT",
        "Ananthapuramu Ward Secretariat-01",
        "అనంతపురం వార్డు సచివాలయం-01",
    ),
    (
        "AP-ANM-WS1",
        "AP-ANM-RYC",
        "WARD_SECRETARIAT",
        "Rayachoti Ward Secretariat-01",
        "రాయచోటి వార్డు సచివాలయం-01",
    ),
    (
        "AP-BPT-WS1",
        "AP-BPT-MUN",
        "WARD_SECRETARIAT",
        "Bapatla Ward Secretariat-01",
        "బాపట్ల వార్డు సచివాలయం-01",
    ),
    (
        "AP-CTR-WS1",
        "AP-CTR-MC",
        "WARD_SECRETARIAT",
        "Chittoor Ward Secretariat-01",
        "చిత్తూరు వార్డు సచివాలయం-01",
    ),
    (
        "AP-KNS-WS1",
        "AP-KNS-AMP",
        "WARD_SECRETARIAT",
        "Amalapuram Ward Secretariat-01",
        "అమలాపురం వార్డు సచివాలయం-01",
    ),
    (
        "AP-EGD-WS1",
        "AP-EGD-RMC",
        "WARD_SECRETARIAT",
        "Rajamahendravaram Ward Secretariat-01",
        "రాజమహేంద్రవరం వార్డు సచివాలయం-01",
    ),
    (
        "AP-ELR-WS1",
        "AP-ELR-EMC",
        "WARD_SECRETARIAT",
        "Eluru Ward Secretariat-01",
        "ఏలూరు వార్డు సచివాలయం-01",
    ),
    (
        "AP-GNT-WS1",
        "AP-GNT-GMC",
        "WARD_SECRETARIAT",
        "Guntur Ward Secretariat-01",
        "గుంటూరు వార్డు సచివాలయం-01",
    ),
    (
        "AP-GNT-VS1",
        "AP-GNT-GP1",
        "WARD_SECRETARIAT",
        "Pedakakani Village Secretariat-01",
        "పెదకాకాని గ్రామ సచివాలయం-01",
    ),
    (
        "AP-KKD-WS1",
        "AP-KKD-KMC",
        "WARD_SECRETARIAT",
        "Kakinada Ward Secretariat-01",
        "కాకినాడ వార్డు సచివాలయం-01",
    ),
    (
        "AP-KRS-WS1",
        "AP-KRS-MMC",
        "WARD_SECRETARIAT",
        "Machilipatnam Ward Secretariat-01",
        "మచిలీపట్నం వార్డు సచివాలయం-01",
    ),
    (
        "AP-KNL-WS1",
        "AP-KNL-KMC",
        "WARD_SECRETARIAT",
        "Kurnool Ward Secretariat-01",
        "కర్నూలు వార్డు సచివాలయం-01",
    ),
    (
        "AP-MKP-WS1",
        "AP-MKP-MUN",
        "WARD_SECRETARIAT",
        "Markapuram Ward Secretariat-01",
        "మార్కాపురం వార్డు సచివాలయం-01",
    ),
    (
        "AP-NDL-WS1",
        "AP-NDL-MUN",
        "WARD_SECRETARIAT",
        "Nandyal Ward Secretariat-01",
        "నంద్యాల వార్డు సచివాలయం-01",
    ),
    (
        "AP-NTR-WS1",
        "AP-NTR-VMC",
        "WARD_SECRETARIAT",
        "Vijayawada Ward Secretariat-01",
        "విజయవాడ వార్డు సచివాలయం-01",
    ),
    (
        "AP-NTR-VS1",
        "AP-NTR-GP1",
        "WARD_SECRETARIAT",
        "Gollapudi Village Secretariat-01",
        "గొల్లపూడి గ్రామ సచివాలయం-01",
    ),
    (
        "AP-PLN-WS1",
        "AP-PLN-NRS",
        "WARD_SECRETARIAT",
        "Narasaraopet Ward Secretariat-01",
        "నరసరావుపేట వార్డు సచివాలయం-01",
    ),
    (
        "AP-PVM-WS1",
        "AP-PVM-MUN",
        "WARD_SECRETARIAT",
        "Parvathipuram Ward Secretariat-01",
        "పార్వతీపురం వార్డు సచివాలయం-01",
    ),
    (
        "AP-PLV-VS1",
        "AP-PLV-GP1",
        "WARD_SECRETARIAT",
        "Rampachodavaram Village Secretariat-01",
        "రంపచోడవరం గ్రామ సచివాలయం-01",
    ),
    (
        "AP-PKM-WS1",
        "AP-PKM-OMC",
        "WARD_SECRETARIAT",
        "Ongole Ward Secretariat-01",
        "ఒంగోలు వార్డు సచివాలయం-01",
    ),
    (
        "AP-NLR-WS1",
        "AP-NLR-NMC",
        "WARD_SECRETARIAT",
        "Nellore Ward Secretariat-01",
        "నెల్లూరు వార్డు సచివాలయం-01",
    ),
    (
        "AP-SSS-WS1",
        "AP-SSS-PTP",
        "WARD_SECRETARIAT",
        "Puttaparthi Ward Secretariat-01",
        "పుట్టపర్తి వార్డు సచివాలయం-01",
    ),
    (
        "AP-SKL-WS1",
        "AP-SKL-SMC",
        "WARD_SECRETARIAT",
        "Srikakulam Ward Secretariat-01",
        "శ్రీకాకుళం వార్డు సచివాలయం-01",
    ),
    (
        "AP-TPT-WS1",
        "AP-TPT-TMC",
        "WARD_SECRETARIAT",
        "Tirupati Ward Secretariat-01",
        "తిరుపతి వార్డు సచివాలయం-01",
    ),
    (
        "AP-VSP-WS1",
        "AP-VSP-GVMC",
        "WARD_SECRETARIAT",
        "GVMC Ward Secretariat-01",
        "విశాఖపట్నం వార్డు సచివాలయం-01",
    ),
    (
        "AP-VZM-WS1",
        "AP-VZM-MC",
        "WARD_SECRETARIAT",
        "Vizianagaram Ward Secretariat-01",
        "విజయనగరం వార్డు సచివాలయం-01",
    ),
    (
        "AP-WGD-WS1",
        "AP-WGD-BVM",
        "WARD_SECRETARIAT",
        "Bhimavaram Ward Secretariat-01",
        "భీమవరం వార్డు సచివాలయం-01",
    ),
    (
        "AP-YSR-WS1",
        "AP-YSR-KMC",
        "WARD_SECRETARIAT",
        "Kadapa Ward Secretariat-01",
        "కడప వార్డు సచివాలయం-01",
    ),
]


def _bbox_polygon(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> dict[str, Any]:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [min_lon, min_lat],
                [max_lon, min_lat],
                [max_lon, max_lat],
                [min_lon, max_lat],
                [min_lon, min_lat],
            ]
        ],
    }


# Synthetic polygons strictly for local dev/testing (NOT authoritative government GIS)
SYNTHETIC_DEV_BOUNDARIES: dict[str, Any] = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {
                "code": "AP",
                "lgd_code": "28",
                "name": "Andhra Pradesh",
                "name_te": "ఆంధ్రప్రదేశ్",
                "level": "STATE",
            },
            "geometry": _bbox_polygon(76.7, 12.6, 84.8, 19.2),
        },
        *[
            {
                "type": "Feature",
                "properties": {
                    "code": d["code"],
                    "lgd_code": d["lgd_code"],
                    "name": d["name"],
                    "name_te": d["name_te"],
                    "level": "DISTRICT",
                    "parent_code": "AP",
                },
                "geometry": _bbox_polygon(*d["bbox"]),
            }
            for d in AP_DISTRICTS
        ],
        {
            "type": "Feature",
            "properties": {
                "code": "AP-NTR-VMC",
                "name": "Vijayawada Municipal Corporation",
                "name_te": "విజయవాడ నగరపాలక సంస్థ",
                "level": "MUNICIPAL_CORPORATION",
                "parent_code": "AP-NTR",
            },
            "geometry": _bbox_polygon(80.55, 16.48, 80.72, 16.58),
        },
    ],
}


def seed_reference_data(
    db: Session, *, include_synthetic_boundaries: bool = False
) -> dict[str, int]:
    dept_map: dict[str, Department] = {}
    created_depts = 0
    for d in AP_DEPARTMENTS:
        existing = db.execute(
            select(Department).where(Department.code == d["code"])
        ).scalar_one_or_none()
        if not existing:
            existing = Department(**d)
            db.add(existing)
            db.flush()
            created_depts += 1
        dept_map[d["code"]] = existing

    created_cats = 0
    for code, name, name_te, dept_code, priority in AP_CATEGORIES:
        existing_cat = db.execute(
            select(GrievanceCategory).where(GrievanceCategory.code == code)
        ).scalar_one_or_none()
        if not existing_cat:
            db.add(
                GrievanceCategory(
                    code=code,
                    name=name,
                    name_te=name_te,
                    department_id=dept_map[dept_code].id,
                    default_priority=priority,
                )
            )
            created_cats += 1

    # Default priority-based SLA policies
    sla_defaults = [
        ("AP Default Critical SLA", "CRITICAL", 2, 24, 12, 24, 48),
        ("AP Default High SLA", "HIGH", 6, 48, 24, 48, 72),
        ("AP Default Medium SLA", "MEDIUM", 12, 72, 48, 72, 120),
        ("AP Default Low SLA", "LOW", 24, 120, 72, 120, 168),
    ]
    created_slas = 0
    for name, prio, ack_h, res_h, l1_h, l2_h, l3_h in sla_defaults:
        exists_sla = db.execute(
            select(SLAPolicy).where(
                SLAPolicy.name == name,
                SLAPolicy.department_id.is_(None),
                SLAPolicy.category_id.is_(None),
                SLAPolicy.jurisdiction_id.is_(None),
            )
        ).scalar_one_or_none()
        if not exists_sla:
            db.add(
                SLAPolicy(
                    name=name,
                    priority=prio,
                    acknowledgement_hours=ack_h,
                    resolution_hours=res_h,
                    escalation_l1_hours=l1_h,
                    escalation_l2_hours=l2_h,
                    escalation_l3_hours=l3_h,
                )
            )
            created_slas += 1

    # Always ensure AP state root and all AP districts exist even without boundary polygons
    ap_state = db.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP")
    ).scalar_one_or_none()
    if not ap_state:
        ap_state = Jurisdiction(
            code="AP",
            lgd_code="28",
            name="Andhra Pradesh",
            name_te="ఆంధ్రప్రదేశ్",
            level=JurisdictionLevel.STATE.value,
            is_authoritative=False,
        )
        db.add(ap_state)
        db.flush()

    jur_by_code: dict[str, Jurisdiction] = {"AP": ap_state}
    created_districts = 0
    for d in AP_DISTRICTS:
        existing_dist = db.execute(
            select(Jurisdiction).where(Jurisdiction.code == d["code"])
        ).scalar_one_or_none()
        if not existing_dist:
            existing_dist = Jurisdiction(
                code=d["code"],
                lgd_code=d["lgd_code"],
                name=d["name"],
                name_te=d["name_te"],
                level=JurisdictionLevel.DISTRICT.value,
                parent_id=ap_state.id,
                is_authoritative=False,
            )
            db.add(existing_dist)
            db.flush()
            created_districts += 1
        jur_by_code[d["code"]] = existing_dist

    created_local_bodies = 0
    for code, parent_code, level, name, name_te in AP_LOCAL_BODIES:
        existing_local = db.execute(
            select(Jurisdiction).where(Jurisdiction.code == code)
        ).scalar_one_or_none()
        if not existing_local:
            parent_jur = jur_by_code.get(parent_code)
            if parent_jur is None:
                parent_jur = db.execute(
                    select(Jurisdiction).where(Jurisdiction.code == parent_code)
                ).scalar_one_or_none()
            existing_local = Jurisdiction(
                code=code,
                name=name,
                name_te=name_te,
                level=level,
                parent_id=parent_jur.id if parent_jur else None,
                is_authoritative=False,
            )
            db.add(existing_local)
            db.flush()
            created_local_bodies += 1
        else:
            existing_local.level = level
            existing_local.name = name
            existing_local.name_te = name_te
        jur_by_code[code] = existing_local
    db.commit()

    imported_boundaries = 0
    if include_synthetic_boundaries:
        imp = import_geojson_boundaries(
            db,
            dataset_name="AP Synthetic Dev Bounding Boxes",
            source_name="LOCAL_DEV_SYNTHETIC_FIXTURE",
            license_name="NON_AUTHORITATIVE_DEV_ONLY",
            is_authoritative=False,
            feature_collection=SYNTHETIC_DEV_BOUNDARIES,
            actor=None,
            notes="Non-authoritative bounding boxes for local dev/tests only.",
        )
        imported_boundaries = imp.feature_count

    return {
        "departments_created": created_depts,
        "categories_created": created_cats,
        "sla_policies_created": created_slas,
        "districts_created": created_districts,
        "local_bodies_created": created_local_bodies,
        "synthetic_boundaries_loaded": imported_boundaries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Andhra Pradesh reference data")
    parser.add_argument(
        "--include-synthetic-boundaries",
        action="store_true",
        help="Also load non-authoritative synthetic test polygons for local dev",
    )
    args = parser.parse_args()
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        result = seed_reference_data(
            db, include_synthetic_boundaries=args.include_synthetic_boundaries
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
