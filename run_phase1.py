import argparse
from src.build_dataset import build_master_dataset
from src.config import END_DATE, START_DATE
from src.fetch_alt_data import run_alt_data
from src.fetch_market_and_macro import run_market_and_macro


def main() -> None:
    parser = argparse.ArgumentParser(description="Exécute la Phase 1 d'Argentina Crash Radar.")
    parser.add_argument("--start", default=START_DATE, help="Date de début (YYYY-MM-DD)")
    parser.add_argument("--end", default=END_DATE, help="Date de fin (YYYY-MM-DD)")
    parser.add_argument("--skip-alt", action="store_true", help="Ignore les sources alternatives (NASA / Trends)")
    args = parser.parse_args()

    print(f"=== Démarrage Phase 1 ({args.start} -> {args.end}) ===")
    run_market_and_macro(start_date=args.start, end_date=args.end)

    if not args.skip_alt:
        run_alt_data(start_date=args.start, end_date=args.end)
    else:
        print("[INFO] Sources alternatives ignorées (--skip-alt).")

    build_master_dataset(start_date=args.start, end_date=args.end)
    print("=== Phase 1 terminée avec succès ===")


if __name__ == "__main__":
    main()