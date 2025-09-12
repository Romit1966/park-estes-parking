# park_estes_app_cloud.py
from __future__ import annotations

import os
import streamlit as st
import pandas as pd
from sqlalchemy import (
    create_engine, MetaData, Table, Column,
    Integer, String, CheckConstraint, Index, text
)
from sqlalchemy.engine import Engine

# ---------- DB CONFIG ----------
# Prefer Streamlit Cloud secrets; then env var; else local SQLite (for local testing)
DATABASE_URL = (
    st.secrets.get("DATABASE_URL") if hasattr(st, "secrets") else None
) or os.getenv("DATABASE_URL") or "sqlite:///parking_local.db"

# Add sslmode=require if using Postgres and it’s missing
if DATABASE_URL.startswith("postgresql") and "sslmode=" not in DATABASE_URL:
    DATABASE_URL += ("?sslmode=require" if "?" not in DATABASE_URL else "&sslmode=require")

engine: Engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)

# ---------- SCHEMA (portable across Postgres/SQLite) ----------
metadata = MetaData()

parking_records = Table(
    "parking_records", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("apartment", String(64), nullable=False),
    Column("parking_number", String(64), nullable=False, unique=True),
    Column("covered", String(16), nullable=False),          # "Covered" or "Uncovered"
    Column("clickers_issued", Integer, nullable=False, default=0),
    Column("car_make", String(64)),
    Column("car_model", String(64)),
    Column("car_color", String(64)),
    Column("license_plate", String(64)),
    CheckConstraint("covered IN ('Covered','Uncovered')", name="ck_covered"),
)
Index("idx_parking_apartment", parking_records.c.apartment)
Index("idx_parking_parkingnum", parking_records.c.parking_number)
Index("idx_parking_license", parking_records.c.license_plate)

# Create table if it doesn't exist
metadata.create_all(engine)

# ---------- HELPERS ----------
def upsert_record(
    apartment: str,
    parking_number: str,
    covered: str,
    clickers_issued: int,
    car_make: str,
    car_model: str,
    car_color: str,
    license_plate: str,
) -> None:
    apartment = (apartment or "").strip()
    parking_number = (parking_number or "").strip()
    license_plate = (license_plate or "").strip()
    car_make = (car_make or "").strip()
    car_model = (car_model or "").strip()
    car_color = (car_color or "").strip()
    covered = covered if covered in ("Covered", "Uncovered") else "Uncovered"

    with engine.begin() as conn:
        # try update
        result = conn.execute(
            parking_records.update()
            .where(parking_records.c.parking_number == parking_number)
            .values(
                apartment=apartment,
                covered=covered,
                clickers_issued=int(clickers_issued or 0),
                car_make=car_make,
                car_model=car_model,
                car_color=car_color,
                license_plate=license_plate,
            )
        )
        if result.rowcount == 0:
            # insert
            conn.execute(
                parking_records.insert().values(
                    apartment=apartment,
                    parking_number=parking_number,
                    covered=covered,
                    clickers_issued=int(clickers_issued or 0),
                    car_make=car_make,
                    car_model=car_model,
                    car_color=car_color,
                    license_plate=license_plate,
                )
            )

def delete_by_parking(parking_number: str) -> int:
    with engine.begin() as conn:
        res = conn.execute(
            parking_records.delete().where(
                parking_records.c.parking_number == parking_number.strip()
            )
        )
        return res.rowcount or 0

def get_record_by_parking(parking_number: str) -> pd.DataFrame | None:
    q = parking_records.select().where(parking_records.c.parking_number == parking_number.strip())
    df = pd.read_sql(q, engine)
    return df if not df.empty else None

def get_records_by_apartment(apartment: str) -> pd.DataFrame | None:
    q = (
        parking_records.select()
        .where(parking_records.c.apartment == apartment.strip())
        .order_by(parking_records.c.parking_number)
    )
    df = pd.read_sql(q, engine)
    return df if not df.empty else None

def all_records_df() -> pd.DataFrame:
    q = text(
        """
        SELECT apartment AS "Apartment #",
               parking_number AS "Parking #",
               covered AS "Covered/Uncovered",
               clickers_issued AS "Clickers Issued",
               car_make AS "Car Make",
               car_model AS "Car Model",
               car_color AS "Car Color",
               license_plate AS "License Plate"
        FROM parking_records
        ORDER BY apartment, parking_number
        """
    )
    return pd.read_sql(q, engine)

# ---------- UI ----------
st.set_page_config(page_title="Park Estes Parking Manager", layout="wide")
st.title("🏢 Park Estes Parking Manager")

if DATABASE_URL.startswith("postgresql"):
    st.caption("Connected to **Supabase Postgres**")
else:
    st.caption("Connected to **local SQLite** (set DATABASE_URL to use Supabase)")

with st.sidebar:
    page = st.radio("Go to", ["Add / Update", "Search", "Reports", "Export"], index=0)
    st.divider()
    st.caption("DB URL (masked):")
    masked = DATABASE_URL
    if "@" in masked:
        masked = masked.split("@")[-1]
    st.code(masked)

if page == "Add / Update":
    st.subheader("Add or Update a Parking Record")
    with st.form("entry_form", clear_on_submit=False):
        c1, c2, c3, c4 = st.columns(4)
        apartment = c1.text_input("Apartment #")
        parking_number = c2.text_input("Parking #")
        covered = c3.selectbox("Covered or Uncovered", ["Covered", "Uncovered"], index=0)
        clickers = c4.number_input("Clickers Issued", min_value=0, max_value=10, value=0, step=1)

        d1, d2, d3, d4 = st.columns(4)
        car_make = d1.text_input("Car Make")
        car_model = d2.text_input("Car Model")
        car_color = d3.text_input("Car Color")
        license_plate = d4.text_input("License Plate")

        submitted = st.form_submit_button("Save / Update Record")

    if submitted:
        if not apartment or not parking_number:
            st.error("Apartment # and Parking # are required.")
        else:
            try:
                upsert_record(apartment, parking_number, covered, clickers, car_make, car_model, car_color, license_plate)
                st.success(f"Saved record for Parking #{parking_number} (Apartment {apartment}).")
            except Exception as e:
                st.error(f"Could not save record: {e}")

    st.divider()
    st.subheader("Current Records (Preview)")
    df = all_records_df()
    st.dataframe(df, use_container_width=True, hide_index=True)

elif page == "Search":
    st.subheader("Search Records")
    t1, t2 = st.tabs(["By Parking #", "By Apartment #"])
    with t1:
        pq = st.text_input("Parking #", key="psearch")
        if st.button("Search by Parking #"):
            res = get_record_by_parking(pq)
            if res is None:
                st.warning("No record found.")
            else:
                st.dataframe(res, use_container_width=True, hide_index=True)
                if st.button("Delete this record"):
                    deleted = delete_by_parking(pq)
                    st.success("Record deleted." if deleted else "Nothing deleted.")
    with t2:
        aq = st.text_input("Apartment #", key="asearch")
        if st.button("Search by Apartment #"):
            res = get_records_by_apartment(aq)
            if res is None:
                st.warning("No records found.")
            else:
                st.dataframe(res, use_container_width=True, hide_index=True)

elif page == "Reports":
    st.subheader("Reports")
    df = all_records_df()
    if df.empty:
        st.info("No data yet. Add some records first.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Apartment → Parking**")
            st.dataframe(df[["Apartment #", "Parking #", "Covered/Uncovered", "License Plate"]],
                         use_container_width=True, hide_index=True)
        with c2:
            st.markdown("**Parking → Apartment**")
            df2 = df[["Parking #", "Apartment #", "Covered/Uncovered", "License Plate"]].sort_values("Parking #")
            st.dataframe(df2, use_container_width=True, hide_index=True)

        st.divider()
        st.markdown("**Summary**")
        totals = pd.DataFrame({
            "Covered": [int((df["Covered/Uncovered"] == "Covered").sum())],
            "Uncovered": [int((df["Covered/Uncovered"] == "Uncovered").sum())],
            "Total Clickers": [int(df["Clickers Issued"].fillna(0).sum())],
        })
        st.dataframe(totals, use_container_width=False, hide_index=True)

        st.divider()
        st.markdown("**Print-Friendly**")
        pf1, pf2 = st.tabs(["Apartment → Parking", "Parking → Apartment"])
        with pf1:
            st.table(df[["Apartment #", "Parking #", "Covered/Uncovered", "Car Make", "Car Model", "Car Color", "License Plate"]])
        with pf2:
            st.table(df2[["Parking #", "Apartment #", "Covered/Uncovered", "License Plate"]])

elif page == "Export":
    st.subheader("Export All Records")
    df = all_records_df()
    if df.empty:
        st.info("No data to export yet.")
    else:
        st.download_button(
            "Download CSV",
            df.to_csv(index=False).encode("utf-8"),
            "park_estes_records.csv",
            "text/csv"
        )
