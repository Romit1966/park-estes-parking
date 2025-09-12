import streamlit as st
import pandas as pd
from sqlalchemy import create_engine, text
import os

# Use Supabase Postgres if DATABASE_URL is set, otherwise fallback to SQLite
import os, streamlit as st
DATABASE_URL = (
    st.secrets.get("DATABASE_URL")  # Streamlit Cloud secrets
    if hasattr(st, "secrets") else None
) or os.getenv("DATABASE_URL") or "sqlite:///parking_local.db"

engine = create_engine(DATABASE_URL, echo=False)

# Create table if not exists
with engine.begin() as conn:
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS parking_records (
            id SERIAL PRIMARY KEY,
            apartment TEXT,
            parking_number TEXT,
            covered BOOLEAN,
            clickers INTEGER,
            car_make TEXT,
            car_model TEXT,
            car_color TEXT,
            license_plate TEXT
        )
    """))

st.title("🏢 Park Estes Parking Manager")

menu = st.sidebar.radio("Navigate", ["Add / Update Record", "Search Records", "Reports"])

if menu == "Add / Update Record":
    st.header("Add or Update Parking Record")
    with st.form("parking_form"):
        apartment = st.text_input("Apartment #")
        parking_number = st.text_input("Parking Space #")
        covered = st.selectbox("Covered?", ["Yes", "No"])
        clickers = st.number_input("How many clickers?", min_value=0, step=1)
        car_make = st.text_input("Car Make")
        car_model = st.text_input("Car Model")
        car_color = st.text_input("Car Color")
        license_plate = st.text_input("License Plate")
        submitted = st.form_submit_button("Save Record")
        
        if submitted:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO parking_records
                        (apartment, parking_number, covered, clickers, car_make, car_model, car_color, license_plate)
                    VALUES (:apartment, :parking_number, :covered, :clickers, :car_make, :car_model, :car_color, :license_plate)
                """), {
                    "apartment": apartment,
                    "parking_number": parking_number,
                    "covered": (covered == "Yes"),
                    "clickers": int(clickers),
                    "car_make": car_make,
                    "car_model": car_model,
                    "car_color": car_color,
                    "license_plate": license_plate
                })
            st.success("✅ Record saved successfully!")

elif menu == "Search Records":
    st.header("Search Parking Records")
    search_type = st.radio("Search by", ["Apartment #", "Parking Space #"])
    query_value = st.text_input(f"Enter {search_type}")
    if st.button("Search"):
        column = "apartment" if search_type == "Apartment #" else "parking_number"
        with engine.begin() as conn:
            result = conn.execute(text(f"SELECT * FROM parking_records WHERE {column} = :val"), {"val": query_value})
            rows = result.fetchall()
        if rows:
            df = pd.DataFrame(rows, columns=result.keys())
            st.dataframe(df)
        else:
            st.warning("No records found.")

elif menu == "Reports":
    st.header("Parking Reports")
    with engine.begin() as conn:
        result = conn.execute(text("SELECT * FROM parking_records"))
        rows = result.fetchall()
    if rows:
        df = pd.DataFrame(rows, columns=result.keys())
        st.dataframe(df)
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("Download CSV", csv, "parking_records.csv", "text/csv")
    else:
        st.info("No records in the database yet.")
