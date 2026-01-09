#!/usr/bin/env python3
"""
Main entry point for the test data factory.
Run from project root: python run_generator.py
"""
import sys
from pathlib import Path

# Add data_factory to path
sys.path.insert(0, str(Path(__file__).parent / "data_factory"))

from generate import DataGenerator

if __name__ == "__main__":
    config_path = Path(__file__).parent / "data_factory" / "config.yaml"
    generator = DataGenerator(str(config_path))
    
    print("=" * 60)
    print("Synthetic Enterprise Order-to-Bill Test Data Factory")
    print("=" * 60)
    print()
    
    data = generator.generate_all()
    generator.save_outputs(data)
    report = generator.validate_and_report(data)
    
    print("\n" + "=" * 60)
    print("Generation Complete!")
    print("=" * 60)
    print(f"\nGenerated tables:")
    for table_name, df in data.items():
        print(f"  - {table_name}: {len(df):,} rows")
    
    print(f"\nOutput directory: data_factory/outputs/")

