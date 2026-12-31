from __future__ import annotations

import pytest
from app.services import reconciliation_service
from app.services.import_store import ImportStore
from app.services.run_store import RunStore
from fastapi.testclient import TestClient


def test_import_requires_confirmation_before_existing_reconciliation_pipeline(
    monkeypatch, authenticated_client: TestClient
) -> None:
    monkeypatch.setattr(reconciliation_service, "run_store", RunStore())
    from app.services import import_service

    monkeypatch.setattr(import_service, "import_store", ImportStore())
    client = authenticated_client
    content = b"Txn Date,Narration,Deposit Amt,Ref No\n2026-09-01,Settlement,123.45,UTR-1\n"
    inspection = client.post(
        "/api/import/inspect", files=[("files", ("bank.csv", content, "text/csv"))]
    )
    assert inspection.status_code == 200
    import_id = inspection.json()["import_id"]
    file_id = inspection.json()["files"][0]["file_id"]
    assert client.post(f"/api/import/{import_id}/reconcile").status_code == 409
    validated = client.post(
        f"/api/import/{import_id}/validate",
        json={
            "mappings": {
                file_id: {
                    "Txn Date": "transaction_date",
                    "Narration": "description",
                    "Deposit Amt": "credit_paise",
                    "Ref No": "utr",
                }
            }
        },
    )
    assert validated.status_code == 200
    reconciled = client.post(f"/api/import/{import_id}/reconcile")
    assert reconciled.status_code == 200
    assert reconciliation_service.run_store.get(reconciled.json()["run_id"]) is not None


def test_import_keeps_duplicate_filenames_in_separate_mapping_and_row_namespaces(
    monkeypatch, authenticated_client: TestClient,
) -> None:
    monkeypatch.setattr(reconciliation_service, "run_store", RunStore())
    from app.services import import_service

    monkeypatch.setattr(import_service, "import_store", ImportStore())
    client = authenticated_client
    headers = b"Txn Date,Narration,Deposit Amt,Ref No\n"
    inspection = client.post(
        "/api/import/inspect",
        files=[
            ("files", ("bank.csv", headers + b"2026-09-01,First,123.45,UTR-1\n", "text/csv")),
            ("files", ("bank.csv", headers + b"2026-09-02,Second,200.00,UTR-2\n", "text/csv")),
        ],
    )

    assert inspection.status_code == 200
    import_id = inspection.json()["import_id"]
    file_ids = [file["file_id"] for file in inspection.json()["files"]]
    assert len(file_ids) == len(set(file_ids)) == 2
    mapping = {
        "Txn Date": "transaction_date",
        "Narration": "description",
        "Deposit Amt": "credit_paise",
        "Ref No": "utr",
    }
    validated = client.post(
        f"/api/import/{import_id}/validate",
        json={"mappings": {file_id: mapping for file_id in file_ids}},
    )

    assert validated.status_code == 200
    reconciled = client.post(f"/api/import/{import_id}/reconcile")
    assert reconciled.status_code == 200
    assert reconciled.json()["tie_out_summary"]["total_bank_credit_paise"] == 32_345


def test_import_rejects_xlsm_traversal_and_scanned_pdf(
    authenticated_client: TestClient,
) -> None:
    client = authenticated_client
    for name, content, expected in [
        ("book.xlsm", b"not-a-workbook", "UNSUPPORTED_FILE_TYPE"),
        ("../escape.csv", b"a\n1\n", "INVALID_FILENAME"),
        ("scan.pdf", b"%PDF-1.4\n% image only\n", "PDF_TEXT_TABLE_REQUIRED"),
    ]:
        response = client.post(
            "/api/import/inspect", files=[("files", (name, content, "application/octet-stream"))]
        )
        assert response.status_code == 400
        assert response.json()["code"] == expected


@pytest.mark.parametrize(
    ("columns", "values", "mapping"),
    [
        (
            "Txn Date,Narration,Deposit Amt,Ref No",
            "not-a-date,Settlement,123.45,UTR-1",
            {
                "Txn Date": "transaction_date",
                "Narration": "description",
                "Deposit Amt": "credit_paise",
                "Ref No": "utr",
            },
        ),
        (
            "Order ID,Created At,Amount,Status",
            "order-1,not-a-datetime,123.45,paid",
            {
                "Order ID": "order_id",
                "Created At": "created_at",
                "Amount": "amount_paise",
                "Status": "status",
            },
        ),
    ],
)
def test_invalid_date_or_datetime_is_a_typed_validation_failure_and_cannot_reconcile(
    columns: str,
    values: str,
    mapping: dict[str, str],
    authenticated_client: TestClient,
) -> None:
    client = authenticated_client
    inspection = client.post(
        "/api/import/inspect",
        files=[("files", ("input.csv", f"{columns}\n{values}\n", "text/csv"))],
    )
    import_id = inspection.json()["import_id"]
    file_id = inspection.json()["files"][0]["file_id"]
    validation = client.post(
        f"/api/import/{import_id}/validate", json={"mappings": {file_id: mapping}}
    )
    assert validation.status_code == 400
    assert validation.json()["code"] == "INVALID_MAPPING_VALUE"
    assert client.post(f"/api/import/{import_id}/reconcile").status_code == 409


def test_imported_settlement_files_match_payments_and_bank_credits(
    monkeypatch, authenticated_client: TestClient
) -> None:
    monkeypatch.setattr(reconciliation_service, "run_store", RunStore())
    from app.services import import_service

    monkeypatch.setattr(import_service, "import_store", ImportStore())
    client = authenticated_client
    payments = b"Payment ID,Order ID,Amount,Status\npay_1,order_1,100.00,captured\n"
    settlements = (
        b"Entity ID,Entry Type,Gross Amount,Credit,Debit,Fee,Tax,Created At,"
        b"Payment ID,Settlement ID,Settlement UTR,Settled At\n"
        b"recon_1,payment,100.00,100.00,0.00,2.00,0.36,2026-01-01T10:00:00+00:00,"
        b"pay_1,setl_1,UTR-1,2026-01-02T10:00:00+00:00\n"
        b"adj_1,adjustment,1.00,0.00,1.00,0.00,0.00,2026-01-01T10:00:00+00:00,"
        b",setl_1,UTR-1,\n"
    )
    bank = (
        b"Transaction ID,Txn Date,Narration,Deposit Amt,UTR\n"
        b"bank_1,2026-01-02,Razorpay,96.64,UTR-1\n"
    )
    inspection = client.post(
        "/api/import/inspect",
        files=[
            ("files", ("payments.csv", payments, "text/csv")),
            ("files", ("settlements.csv", settlements, "text/csv")),
            ("files", ("bank.csv", bank, "text/csv")),
        ],
    ).json()
    mappings = {
        file["file_id"]: {
            item["source_column"]: item["target_field"] for item in file["suggestions"]
        }
        for file in inspection["files"]
    }
    import_id = inspection["import_id"]
    validated = client.post(f"/api/import/{import_id}/validate", json={"mappings": mappings})
    assert validated.status_code == 200
    run = client.post(f"/api/import/{import_id}/reconcile").json()
    assert run["tie_out_summary"] == {
        "total_bank_credit_paise": 9_664,
        "explained_bank_credit_paise": 9_664,
        "unexplained_residual_paise": 0,
    }


def test_workbook_sheets_are_inspected_as_separate_sources(
    authenticated_client: TestClient,
) -> None:
    from io import BytesIO

    from openpyxl import Workbook

    workbook = Workbook()
    orders = workbook.active
    orders.title = "Orders"
    orders.append(["Order ID", "Created At", "Amount", "Status"])
    orders.append(["order_1", "2026-01-01T10:00:00+00:00", "100.00", "paid"])
    payments = workbook.create_sheet("Payments")
    payments.append(["Payment ID", "Order ID", "Amount", "Status"])
    payments.append(["pay_1", "order_1", "100.00", "captured"])
    stream = BytesIO()
    workbook.save(stream)
    response = authenticated_client.post(
        "/api/import/inspect",
        files=[("files", ("data.xlsx", stream.getvalue(), "application/octet-stream"))],
    )
    assert response.status_code == 200
    files = response.json()["files"]
    assert [(file["file_id"], file["candidate_role"]) for file in files] == [
        ("file_1", "orders"),
        ("file_2", "payments"),
    ]
