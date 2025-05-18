import streamlit as st
import openai
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail
from datetime import datetime

def load_keys():
    sendgrid_key = st.secrets["SENDGRID_API_KEY"]
    openai.api_key = st.secrets["OPENAI_API_KEY"]
    return sendgrid_key

def email_tool(crm_df):
    st.sidebar.subheader("✉️ AI Email Generator + Sender")

    if crm_df.empty or "Company Name" not in crm_df.columns:
        st.sidebar.warning("CRM data is empty or missing 'Company Name'.")
        return crm_df

    selected_row = st.sidebar.selectbox("Pick a Lead", crm_df["Company Name"].fillna("Unnamed"))
    selected_data = crm_df[crm_df["Company Name"] == selected_row].iloc[0]

    recipient_email = st.sidebar.text_input("Recipient Email", selected_data.get("Emails (GPT)", ""))
    subject = st.sidebar.text_input("Subject", "Introduction & Collaboration Opportunity")

    if "generated_email" not in st.session_state:
        st.session_state.generated_email = ""

    if st.sidebar.button("🧠 Generate Draft with AI"):
        lead_info = {
            "Company Name": selected_data.get("Company Name", ""),
            "Investment Interests": selected_data.get("Investment Interests", ""),
            "Contact Names": selected_data.get("Contact Names", ""),
            "Page Type": selected_data.get("Page Type", ""),
        }

        prompt = f"""Write a concise, professional introductory email to {lead_info['Company Name']}.
They are interested in: {lead_info['Investment Interests']}.
Mention that we reviewed their site and would like to connect. Tone: friendly and formal."""

        try:
            response = openai.ChatCompletion.create(
                model="gpt-4",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=300
            )
            st.session_state.generated_email = response['choices'][0]['message']['content']
        except Exception as e:
            st.sidebar.error(f"OpenAI failed: {e}")

    email_body = st.sidebar.text_area("Email Body", st.session_state.generated_email, height=300)

    if st.sidebar.button("📤 Send Email via SendGrid"):
        if not recipient_email or not email_body or not subject:
            st.sidebar.warning("Please fill all fields.")
        else:
            try:
                SENDGRID_API_KEY = load_keys()
                message = Mail(
                    from_email="your_email@example.com",  # Replace with verified sender
                    to_emails=recipient_email,
                    subject=subject,
                    plain_text_content=email_body
                )
                sg = SendGridAPIClient(SENDGRID_API_KEY)
                response = sg.send(message)
                if response.status_code in {200, 202}:
                    st.sidebar.success("✅ Email sent successfully!")
                    crm_df.loc[crm_df["Company Name"] == selected_row, "Last Email Sent"] = datetime.utcnow().isoformat() + "Z"
                else:
                    st.sidebar.error(f"SendGrid failed: Status {response.status_code}")
            except Exception as e:
                st.sidebar.error(f"Send failed: {e}")

    return crm_df
