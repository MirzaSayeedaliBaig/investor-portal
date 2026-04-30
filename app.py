import streamlit as st
import mysql.connector
import hashlib
import pandas as pd
import datetime
import plotly.express as px

# --- Page Config ---
st.set_page_config(page_title="Client Portal", page_icon="📈", layout="wide")

# --- Helper Functions ---
def get_db_connection():
    # This securely connects to Hostinger using Streamlit Secrets
    return mysql.connector.connect(
        host=st.secrets["DB_HOST"],
        user=st.secrets["DB_USER"],
        password=st.secrets["DB_PASS"],
        database=st.secrets["DB_NAME"]
    )

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def check_login(username, password):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT user_id, password_hash, role FROM users WHERE username = %s", (username,))
    user = c.fetchone()
    conn.close()
    
    if user and user[1] == hash_password(password):
        return {"user_id": user[0], "role": user[2]}
    return None

# --- Session State ---
if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False
if 'role' not in st.session_state:
    st.session_state['role'] = None
if 'user_id' not in st.session_state:
    st.session_state['user_id'] = None

# --- Admin Dashboard ---
def admin_dashboard():
    st.sidebar.success("Logged in as Admin")
    st.title("Admin Control Panel")
    
    conn = get_db_connection()
    
    query = """
        SELECT u.user_id, u.username, i.investment_id, i.principal_amount, i.roi_percentage, i.term_months 
        FROM users u 
        JOIN investments i ON u.user_id = i.user_id 
        WHERE u.role = 'Investor'
    """
    investor_df = pd.read_sql_query(query, conn)
    
    # --- Section 1: Register Investor ---
    st.subheader("1. Register New Investor & Contract")
    with st.form("register_investor_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            new_username = st.text_input("Investor Username (e.g., client_name)")
            new_password = st.text_input("Temporary Password", type="password")
            principal = st.number_input("Principal Amount (₹)", min_value=1000.0, step=1000.0)
        with col2:
            roi = st.number_input("Monthly ROI (%)", min_value=1.0, value=7.0, step=0.1)
            start_date = st.date_input("Investment Start Date", datetime.date.today())
            term_months = st.number_input("Term Length (Months)", min_value=1, value=11, step=1)
            
        if st.form_submit_button("Register & Create Contract"):
            if new_username and new_password:
                c = conn.cursor()
                try:
                    c.execute("INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)", 
                              (new_username, hash_password(new_password), 'Investor'))
                    new_user_id = c.lastrowid
                    c.execute("""INSERT INTO investments 
                                 (user_id, principal_amount, roi_percentage, start_date, term_months) 
                                 VALUES (%s, %s, %s, %s, %s)""", 
                              (new_user_id, principal, roi, start_date, term_months))
                    conn.commit()
                    st.success(f"Successfully registered {new_username}!")
                    st.rerun()
                except mysql.connector.IntegrityError:
                    st.error("That username already exists. Please choose another.")
            else:
                st.warning("Please fill out both username and password.")

    st.markdown("---")

    # --- Section 2: Log Payouts ---
    st.subheader("2. Log Monthly Payouts")
    if not investor_df.empty:
        payout_target = st.selectbox("Select Investor to Log Payment", options=investor_df['username'].tolist(), key="payout_select")
        target_data = investor_df[investor_df['username'] == payout_target].iloc[0]
        
        expected_payout = float(target_data['principal_amount']) * (float(target_data['roi_percentage']) / 100)
        
        with st.form("payout_form", clear_on_submit=True):
            colA, colB = st.columns(2)
            with colA:
                payout_date = st.date_input("Date of Payment", datetime.date.today())
            with colB:
                amount_paid = st.number_input("Amount Paid (₹)", value=expected_payout, step=100.0)
                
            if st.form_submit_button("Log Payment to Ledger"):
                c = conn.cursor()
                c.execute("INSERT INTO payouts (investment_id, payout_date, amount) VALUES (%s, %s, %s)",
                          (int(target_data['investment_id']), payout_date, amount_paid))
                conn.commit()
                st.success(f"Successfully logged ₹{amount_paid:,.2f} payment for {payout_target}!")
    else:
        st.info("No active investors found.")

    st.markdown("---")

    # --- Section 3: Allocate Portfolio ---
    st.subheader("3. Assign Stock Allocations")
    if not investor_df.empty:
        alloc_target = st.selectbox("Select Investor for Allocation", options=investor_df['username'].tolist(), key="alloc_select")
        target_inv_id = int(investor_df[investor_df['username'] == alloc_target]['investment_id'].iloc[0])
        
        with st.form("allocation_form", clear_on_submit=True):
            col3, col4 = st.columns(2)
            with col3:
                stock_name = st.text_input("Stock/Company Name")
            with col4:
                allocation_pct = st.number_input("Allocation Percentage (%)", min_value=1.0, max_value=100.0, step=1.0)
                
            if st.form_submit_button("Add to Portfolio"):
                if stock_name:
                    c = conn.cursor()
                    c.execute("INSERT INTO allocations (investment_id, stock_name, allocation_percentage) VALUES (%s, %s, %s)", 
                              (target_inv_id, stock_name, allocation_pct))
                    conn.commit()
                    st.success(f"Added {allocation_pct}% allocation in {stock_name} for {alloc_target}!")
                else:
                    st.warning("Please enter a stock name.")
                    
    st.markdown("---")

    # --- Section 4: Manage Contracts ---
    st.subheader("4. Manage Contracts")
    if not investor_df.empty:
        edit_target = st.selectbox("Select Investor to Manage", options=investor_df['username'].tolist(), key="manage_select")
        target_data = investor_df[investor_df['username'] == edit_target].iloc[0]
        
        tab1, tab2 = st.tabs(["✏️ Edit Contract", "🗑️ Delete Investor"])
        with tab1:
            with st.form("edit_form"):
                new_principal = st.number_input("Update Principal (₹)", value=float(target_data['principal_amount']), step=1000.0)
                new_roi = st.number_input("Update ROI (%)", value=float(target_data['roi_percentage']), step=0.1)
                new_term = st.number_input("Update Term (Months)", value=int(target_data['term_months']), step=1)
                
                if st.form_submit_button("Save Changes"):
                    c = conn.cursor()
                    c.execute("""UPDATE investments SET principal_amount = %s, roi_percentage = %s, term_months = %s 
                                 WHERE investment_id = %s""",
                              (new_principal, new_roi, new_term, int(target_data['investment_id'])))
                    conn.commit()
                    st.success(f"Updated contract details for {edit_target}!")
                    st.rerun() 
                    
        with tab2:
            st.error(f"Warning: This will permanently delete {edit_target} and all their data.")
            if st.button(f"Yes, Delete {edit_target}", type="primary"):
                c = conn.cursor()
                c.execute("DELETE FROM payouts WHERE investment_id = %s", (int(target_data['investment_id']),))
                c.execute("DELETE FROM allocations WHERE investment_id = %s", (int(target_data['investment_id']),))
                c.execute("DELETE FROM investments WHERE investment_id = %s", (int(target_data['investment_id']),))
                c.execute("DELETE FROM users WHERE user_id = %s", (int(target_data['user_id']),))
                conn.commit()
                st.success(f"Successfully deleted {edit_target}.")
                st.rerun()

    conn.close()

# --- Investor Dashboard ---
def investor_dashboard():
    st.sidebar.info("Logged in as Investor")
    st.title("My Investment Portfolio")
    
    user_id = st.session_state['user_id']
    conn = get_db_connection()
    
    inv_query = "SELECT * FROM investments WHERE user_id = %s"
    inv_df = pd.read_sql_query(inv_query, conn, params=(user_id,))
    
    if inv_df.empty:
        st.warning("No active investment contracts found.")
        conn.close()
        return

    investment_id = inv_df['investment_id'].iloc[0]
    principal = inv_df['principal_amount'].iloc[0]
    roi = inv_df['roi_percentage'].iloc[0]
    start_date_str = inv_df['start_date'].iloc[0]
    term_months = inv_df['term_months'].iloc[0]
    
    # Handle pandas date conversion correctly for MySQL output
    start_date = pd.to_datetime(start_date_str).date()
    end_date = start_date + pd.DateOffset(months=int(term_months))
    today = datetime.date.today()
    monthly_payout = float(principal) * (float(roi) / 100)
    days_passed = (today - start_date).days
    months_passed = max(0, min(int(term_months), int(days_passed / 30.44)))
    progress_pct = months_passed / float(term_months)

    st.subheader("Financial Overview")
    col1, col2, col3 = st.columns(3)
    col1.metric("Principal Invested", f"₹{principal:,.2f}")
    col2.metric("Monthly ROI", f"{roi}%")
    col3.metric("Monthly Payout", f"₹{monthly_payout:,.2f}")

    st.markdown("---")
    st.subheader("Contract Timeline")
    st.write(f"**Start Date:** {start_date.strftime('%B %d, %Y')} | **End Date:** {end_date.strftime('%B %d, %Y')}")
    st.progress(progress_pct)
    st.caption(f"Completed {months_passed} out of {term_months} months.")

    st.markdown("---")
    st.subheader("Payment History")
    payout_query = "SELECT payout_date as 'Date Paid', amount as 'Amount (₹)' FROM payouts WHERE investment_id = %s ORDER BY payout_date DESC"
    payout_df = pd.read_sql_query(payout_query, conn, params=(int(investment_id),))
    
    if not payout_df.empty:
        payout_df['Amount (₹)'] = payout_df['Amount (₹)'].apply(lambda x: f"₹{x:,.2f}")
        st.dataframe(payout_df, use_container_width=True, hide_index=True)
    else:
        st.info("No payments have been logged yet.")

    st.markdown("---")
    st.subheader("Current Stock Allocations")
    alloc_query = "SELECT stock_name, allocation_percentage FROM allocations WHERE investment_id = %s"
    alloc_df = pd.read_sql_query(alloc_query, conn, params=(int(investment_id),))
    conn.close()

    if not alloc_df.empty:
        fig = px.pie(alloc_df, values='allocation_percentage', names='stock_name', hole=0.4, 
                     title='Allocation Breakdown', color_discrete_sequence=px.colors.qualitative.Pastel)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Your portfolio allocations have not been assigned yet.")

# --- Main App Logic ---
def main():
    if not st.session_state['logged_in']:
        st.title("Secure Portal Login")
        st.markdown("---")
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Login"):
                user_data = check_login(username, password)
                if user_data:
                    st.session_state['logged_in'] = True
                    st.session_state['role'] = user_data['role']
                    st.session_state['user_id'] = user_data['user_id']
                    st.rerun()
                else:
                    st.error("Invalid username or password.")
    else:
        if st.session_state['role'] == "Admin":
            admin_dashboard()
        elif st.session_state['role'] == "Investor":
            investor_dashboard()
        if st.sidebar.button("Logout"):
            st.session_state.clear()
            st.rerun()

if __name__ == '__main__':
    main()