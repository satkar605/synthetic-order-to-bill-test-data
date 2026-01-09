# Synthetic Enterprise Order-to-Bill Test Data Factory

A production-ready synthetic data generator for enterprise eCommerce order-to-bill flows. Generates realistic test datasets with controlled edge case injection to harden QA processes and reduce costly test cycle rebuilds.

## Overview

This tool generates comprehensive test data covering the complete enterprise customer lifecycle:
- **Customer Onboarding**: Accounts with Tax IDs, contracts, plan selection
- **Order Lifecycle**: Orders from multiple channels with line items and provisioning
- **Billing & Payments**: Monthly invoices with tax calculations and payment processing
- **Support**: Tickets linked to orders/invoices with SLA tracking

## Key Features

✅ **Production-Like Data**: Realistic relationships and business logic  
✅ **Controlled Edge Cases**: Configurable injection of realistic failure modes  
✅ **Data Quality Validation**: Automated checks for referential integrity and business rules  
✅ **BI-Ready Output**: Star schema dimensional model for analytics  
✅ **Executive Reporting**: Daily KPI tables with dataset health scores  
✅ **Platform Configurable**: Support for Premier, SSP, and Globys-style outputs

## Project Structure

```
test-data/
├── data_factory/
│   ├── config.yaml          # Configuration (edge cases, generation params)
│   ├── generate.py          # Main data generator
│   ├── models.py            # Pydantic schemas
│   ├── rules.py             # Data quality validation
│   ├── seed/                # Reference data
│   │   ├── plans.json
│   │   ├── skus.json
│   │   └── tax_rates.json
│   └── outputs/             # Generated operational tables
├── warehouse/
│   ├── build_star_schema.py # Star schema builder
│   ├── kpis.py              # KPI calculator
│   └── outputs/             # Dimensional model outputs
├── checks/
│   └── pandera_checks.py     # Schema validation
└── README.md
```

## Installation

```bash
# Clone or navigate to project directory
cd test-data

# Install dependencies
pip install -r requirements.txt
```

## Quick Start

### 1. Generate Test Data

```bash
cd data_factory
python generate.py
```

This will:
- Generate 500 customers, 2,000 orders, and 3 months of invoices
- Inject configured edge cases (missing tax IDs, stuck provisioning, etc.)
- Save operational tables to `data_factory/outputs/` as Parquet files
- Run data quality validation and print a validation report

### 2. Build Star Schema

```bash
cd warehouse
python build_star_schema.py
```

Creates BI-friendly dimensional model:
- **Dimensions**: `dim_customer`, `dim_plan`, `dim_date`
- **Facts**: `fact_orders`, `fact_billing`, `fact_tickets`

### 3. Generate Executive KPIs

```bash
cd warehouse
python kpis.py
```

Generates `kpi_test_readiness_daily` table with:
- Order completeness %
- Provisioning SLA breach rate
- Invoice reconciliation pass rate
- Payment success rate
- Ticket volume and resolution metrics
- **Dataset health score** (0-100)

### 4. Validate Data Quality

```bash
cd checks
python pandera_checks.py
```

Validates all tables against Pandera schemas.

## Configuration

Edit `data_factory/config.yaml` to customize:

### Generation Parameters
```yaml
generation:
  num_customers: 500
  num_orders: 2000
  months_of_invoices: 3
  start_date: "2024-01-01"
  end_date: "2024-03-31"
```

### Edge Case Injection Rates
```yaml
edge_cases:
  missing_tax_id:
    rate: 0.015  # 1.5%
    channels: ["affiliate", "internal"]
  
  duplicate_tax_id:
    rate: 0.005  # 0.5%
  
  contract_after_order:
    rate: 0.01  # 1%
  
  provisioning_stuck:
    rate: 0.03  # 3%
    sla_hours: 48
  
  invoice_calculation_error:
    rate: 0.002  # 0.2%
  
  payment_retry_pattern:
    rate: 0.05  # 5% fail twice then succeed
  
  ticket_before_order:
    rate: 0.02  # 2% created before order exists
```

## Edge Cases Implemented

The generator injects realistic failure modes that break downstream workflows:

1. **Missing Tax ID** (1-2%): Only for specific channels (affiliate, internal)
2. **Duplicate Tax ID** (0.5%): Simulates upstream identity issues
3. **Contract Start After Order** (1%): Bad source ordering
4. **Provisioning Stuck Beyond SLA** (3%): Events stuck in "in_progress" >48 hours
5. **Invoice Calculation Errors** (0.2%): `total ≠ subtotal + tax`
6. **Payment Retry Pattern** (5%): Fail twice, then succeed (tests retry logic)
7. **Tickets Before Orders** (2%): Race condition simulation
8. **Customer Churn/Resurrect** (3%): Inactive 60+ days then new order

## Data Quality Rules

The validation system checks:

- ✅ **Referential Integrity**: All foreign keys valid
- ✅ **Business Rules**: Tax ID requirements, contract ordering
- ✅ **Invoice Reconciliation**: `total = subtotal + tax` (with tolerance)
- ✅ **SLA Compliance**: Provisioning events within 48-hour SLA
- ✅ **Schema Validation**: Pandera schema checks

## Output Tables

### Operational Tables
- `customers`: Customer master data
- `contracts`: Customer contracts and plans
- `orders`: Order headers
- `order_items`: Order line items
- `provisioning_events`: Provisioning status changes
- `invoices`: Monthly invoices
- `payments`: Payment transactions
- `tickets`: Support tickets

### Star Schema
- `dim_customer`: Customer dimension with SCD attributes
- `dim_plan`: Plan dimension
- `dim_date`: Date dimension
- `fact_orders`: Order facts with metrics
- `fact_billing`: Billing facts with payment tracking
- `fact_tickets`: Ticket facts with SLA metrics

### Executive Reporting
- `kpi_test_readiness_daily`: Daily KPI snapshot with health score

## Usage Examples

### Generate Data for Specific Platform

Edit `config.yaml`:
```yaml
platforms:
  premier:
    enabled: true
  ssp:
    enabled: false
```

### Export as CSV Instead of Parquet

```yaml
output:
  format: "csv"
  compress: false
```

### Adjust Edge Case Rates

```yaml
edge_cases:
  provisioning_stuck:
    rate: 0.05  # Increase to 5%
    sla_hours: 24  # Stricter SLA
```

## Interview Talking Points

When discussing this project:

1. **"Built an internal synthetic dataset generator that mirrors enterprise order-to-bill flows"**
   - Covers complete customer lifecycle from onboarding to support
   - Maintains referential integrity across 8+ related tables
   - Realistic business logic (tax calculations, SLA tracking, payment retries)

2. **"Injected realistic failure modes to harden QA and reduce costly rebuild cycles"**
   - 8 different edge case types with configurable rates
   - Simulates real-world data quality issues (duplicate tax IDs, calculation errors)
   - Tests downstream workflow resilience

3. **"Added automated validation rules and executive readiness score"**
   - Data quality rules catch integrity issues early
   - Health score (0-100) provides go/no-go decision support
   - Daily KPI tables enable executive reporting

4. **"Made it configurable by platform (Premier, SSP, Globys) and channel"**
   - YAML-based configuration for easy customization
   - Platform-specific plan filtering
   - Channel-specific edge case injection

## Technical Stack

- **Python 3.8+**
- **pandas**: Data manipulation
- **numpy**: Numerical operations
- **faker**: Realistic fake data generation
- **pydantic**: Data validation and schemas
- **pandera**: DataFrame schema validation
- **pyarrow**: Parquet I/O

## Future Enhancements

- [ ] Add Great Expectations integration
- [ ] Support for SQLite/Postgres export
- [ ] Time-series data generation (hourly/daily aggregations)
- [ ] Customer churn/resurrect pattern implementation
- [ ] Multi-tenant data generation
- [ ] Data masking/anonymization utilities

## License

Internal use only.

