"""Seed 3 real live-verified HoReCa preset searches into SQLite."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Settings, build_genai_client  # noqa: E402
from backend.connectors.sensor_telegram import SensorTelegramConnector  # noqa: E402
from backend.connectors.twogis import TwoGisConnector  # noqa: E402
from backend.enrichment.dadata import DaDataEnricher  # noqa: E402
from backend.pipeline.orchestrator import ProgressBus, SearchOrchestrator  # noqa: E402
from backend.storage.db import Database  # noqa: E402

PRESETS = [
    {
        "category": "сыр моцарелла для пиццы оптом",
        "city": "Екатеринбург",
        "requirements": ["Меркурий", "доставка"],
    },
    {
        "category": "упаковка для суши и роллов оптом",
        "city": "Москва",
        "requirements": ["доставка"],
    },
    {
        "category": "лосось охлажденный оптом для ресторанов",
        "city": "Казань",
        "requirements": ["Меркурий"],
    },
    {
        "category": "мясо, рыба и сливочное масло оптом",
        "city": "Москва",
        "requirements": ["Меркурий", "доставка"],
    },
]


async def seed(reset: bool) -> None:
    cfg = Settings()
    if not cfg.gemini_api_key.strip():
        print("ERROR: GEMINI_API_KEY is missing in .env", file=sys.stderr)
        sys.exit(1)

    db_path = cfg.resolved_db_path()
    if reset:
        for suffix in ("", "-wal", "-shm"):
            p = Path(f"{db_path}{suffix}")
            if p.exists():
                p.unlink()

    db = Database(db_path, stale_after_days=cfg.stale_after_days)
    await db.init_db()
    demo_user = await db.ensure_demo_user(cfg.demo_username)

    existing = await db.list_searches(user_id=demo_user["id"], limit=100)
    existing_keys = {(s.category.lower(), s.city.lower()) for s in existing}

    bus = ProgressBus()
    client = build_genai_client(cfg)
    enricher = DaDataEnricher(api_key=cfg.dadata_api_key)
    sensor_connector = SensorTelegramConnector(
        database_url=cfg.sensor_readonly_database_url,
        genai_client=client,
        model=cfg.gemini_extract_model,
        max_offers=cfg.max_sensor_offers,
        verify_model=cfg.gemini_decision_model,
    )
    twogis_connector = TwoGisConnector(api_key=cfg.twogis_api_key)
    orchestrator = SearchOrchestrator(
        settings=cfg,
        db=db,
        progress_bus=bus,
        genai_client=client,
        dadata_enricher=enricher,
        sensor_connector=sensor_connector,
        twogis_connector=twogis_connector,
    )

    sources_to_use = ["web", "maps", "b2b"]
    if sensor_connector.enabled:
        sources_to_use.append("sensor")
    if twogis_connector.enabled:
        sources_to_use.append("twogis")
    print(
        f"Seeding presets into {db_path} "
        f"(DaData={enricher.enabled}, Sensor={sensor_connector.enabled}, "
        f"2GIS={twogis_connector.enabled})"
    )
    for preset in PRESETS:
        key = (preset["category"].lower(), preset["city"].lower())
        if not reset and key in existing_keys:
            print(f"SKIP existing: {preset['category']} ({preset['city']})")
            continue

        sid = await db.create_search(
            category=preset["category"],
            city=preset["city"],
            requirements=preset["requirements"],
            sources=sources_to_use,
            is_preset=True,
            user_id=demo_user["id"],
        )
        await orchestrator.run_search(
            search_id=sid,
            category=preset["category"],
            city=preset["city"],
            requirements=preset["requirements"],
            sources=sources_to_use,
        )
        detail = await db.get_search(sid)
        assert detail is not None
        ok_cards = [c for c in detail.suppliers if c.fetch_status == "ok"]
        dd_cnt = sum(1 for c in ok_cards if c.dadata is not None)
        sensor_cnt = sum(1 for c in ok_cards if c.source_type == "sensor")
        top_score = ok_cards[0].score if ok_cards else 0
        dur = detail.stats.get("duration_sec", "?")
        print(
            f"PRESET [{sid}] {preset['category']} ({preset['city']}): "
            f"ok={len(ok_cards)}, sensor={sensor_cnt}, dadata={dd_cnt}, "
            f"top_score={top_score}, duration={dur}s"
        )
        if len(ok_cards) < 3:
            print(
                f"WARNING: Preset {preset['category']} yielded only {len(ok_cards)} ok suppliers",
                file=sys.stderr,
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed preset HoReCa supplier searches.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Remove existing SQLite database before seeding fresh presets.",
    )
    args = parser.parse_args()
    asyncio.run(seed(reset=args.reset))


if __name__ == "__main__":
    main()
