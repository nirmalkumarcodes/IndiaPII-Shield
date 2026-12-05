from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentTemplate:
    """Template definition pairing domain and language metadata with a placeholder string."""

    domain: str
    language: str
    body: str
    has_pii: bool = True


TEMPLATES: tuple[DocumentTemplate, ...] = (
    # --- Bank statements ---
    DocumentTemplate(
        domain="bank_statement",
        language="en",
        body=(
            "Account Statement | Branch: {fill:city} | IFSC: {ent:IFSC} | "
            "Statement Date: {neg:date} | Ref: {neg:utr_ref}\n"
            "Registered Mobile: {ent:PHONE} | Linked PAN: {ent:PAN}\n"
            "UPI Transfer ({ent:UPI_ID}) for {fill:amount} | Order {neg:order_id}"
        ),
    ),
    DocumentTemplate(
        domain="bank_statement",
        language="en",
        body=(
            "Monthly Ledger - {fill:company} | GSTIN: {ent:GSTIN} | "
            "Settlement IFSC: {ent:IFSC} | Settlement Date: {neg:date}\n"
            "Beneficiary UPI: {ent:UPI_ID} | Batch ID: {neg:non_aadhaar_12digit} | "
            "Amount: {fill:amount}"
        ),
    ),
    DocumentTemplate(
        domain="bank_statement",
        language="hi",
        body=(
            "बैंक विवरण | शाखा: {fill:city} | आईएफएससी (IFSC): {ent:IFSC} | "
            "दिनांक: {neg:date}\n"
            "पंजीकृत मोबाइल: {ent:PHONE} | पैन (PAN): {ent:PAN}\n"
            "यूपीआई भुगतान {ent:UPI_ID} राशि {fill:amount} | संदर्भ संख्या: {neg:utr_ref}"
        ),
    ),
    DocumentTemplate(
        domain="bank_statement",
        language="hinglish",
        body=(
            "Bank statement {neg:date} ka summary: Branch {fill:city}, IFSC {ent:IFSC}.\n"
            "UPI payment {ent:UPI_ID} se {fill:amount} debit hua, "
            "merchant GSTIN {ent:GSTIN} aur order ref {neg:order_id}. "
            "Alert SMS mobile {ent:PHONE} par gaya."
        ),
    ),
    # --- KYC forms ---
    DocumentTemplate(
        domain="kyc_form",
        language="en",
        body=(
            "KYC Verification Form ({fill:city}, Zone {neg:pin_code})\n"
            "Aadhaar No: {ent:AADHAAR} | PAN: {ent:PAN}\n"
            "Contact Phone: {ent:PHONE} | Form Ref: {neg:non_aadhaar_12digit} | "
            "Submitted On: {neg:date}"
        ),
    ),
    DocumentTemplate(
        domain="kyc_form",
        language="en",
        body=(
            "Merchant Onboarding ({fill:company})\n"
            "Business GSTIN: {ent:GSTIN} | Proprietor PAN: {ent:PAN}\n"
            "Payout IFSC: {ent:IFSC} | Payout UPI: {ent:UPI_ID} | "
            "Courier Kit: {neg:tracking_number}"
        ),
    ),
    DocumentTemplate(
        domain="kyc_form",
        language="hi",
        body=(
            "केवाईसी (KYC) आवेदन पत्र | शहर: {fill:city} ज़ोन कोड: {neg:pin_code}\n"
            "आधार संख्या: {ent:AADHAAR} | पैन कार्ड: {ent:PAN}\n"
            "मोबाइल नंबर: {ent:PHONE} | बैंक IFSC: {ent:IFSC} | "
            "आवेदन संख्या: {neg:non_aadhaar_12digit}"
        ),
    ),
    DocumentTemplate(
        domain="kyc_form",
        language="hinglish",
        body=(
            "KYC update request for {fill:company} ({fill:city} - {neg:pin_code}):\n"
            "Mera Aadhaar {ent:AADHAAR} aur PAN {ent:PAN} verify kar do. "
            "Callback number {ent:PHONE} hai aur UPI {ent:UPI_ID}. "
            "Tracking ID {neg:tracking_number} mila tha."
        ),
    ),
    # --- Support chats ---
    DocumentTemplate(
        domain="support_chat",
        language="en",
        body=(
            "Customer: Hi, my order {neg:order_id} placed on {neg:date} failed.\n"
            "Agent: Please share your UPI ID and phone for refund.\n"
            "Customer: UPI is {ent:UPI_ID}, phone {ent:PHONE}, and IFSC {ent:IFSC}."
        ),
    ),
    DocumentTemplate(
        domain="support_chat",
        language="hi",
        body=(
            "ग्राहक: नमस्ते, मेरा ऑर्डर {neg:order_id} अभी तक नहीं आया, "
            "ट्रैकिंग {neg:tracking_number} है।\n"
            "सहायक: कृपया अपना मोबाइल नंबर और आधार या पैन विवरण साझा करें।\n"
            "ग्राहक: मोबाइल {ent:PHONE}, पैन {ent:PAN}, और आधार {ent:AADHAAR} है।"
        ),
    ),
    DocumentTemplate(
        domain="support_chat",
        language="hinglish",
        body=(
            "User: Bhai mera {fill:amount} refund abhi tak nahi aaya ({neg:utr_ref}).\n"
            "Agent: Apna PAN, Aadhaar ya GSTIN bhejo verification ke liye.\n"
            "User: PAN {ent:PAN}, Aadhaar {ent:AADHAAR}, GSTIN {ent:GSTIN}, "
            "phone {ent:PHONE} aur IFSC {ent:IFSC} note karo."
        ),
    ),
    # --- Hard-negative-only documents (zero PII) ---
    DocumentTemplate(
        domain="support_chat",
        language="en",
        has_pii=False,
        body=(
            "Customer: Checking status of order {neg:order_id} dated {neg:date}.\n"
            "Agent: Shipment {neg:tracking_number} to Zone {neg:pin_code} is in transit. "
            "Reference batch {neg:non_aadhaar_12digit} and UTR {neg:utr_ref} logged."
        ),
    ),
    DocumentTemplate(
        domain="bank_statement",
        language="hinglish",
        has_pii=False,
        body=(
            "Settlement check {fill:city}: invoice {neg:order_id}, date {neg:date}, "
            "ledger ticket {neg:non_aadhaar_12digit}, UTR {neg:utr_ref}, amount {fill:amount}."
        ),
    ),
    DocumentTemplate(
        domain="kyc_form",
        language="hi",
        has_pii=False,
        body=(
            "दस्तावेज़ ट्रैकिंग सूचना: शहर {fill:city}, ज़ोन {neg:pin_code}, "
            "कूरियर नंबर {neg:tracking_number}, रसीद क्रमांक {neg:non_aadhaar_12digit}, "
            "तिथि {neg:date}।"
        ),
    ),
    # --- T6 Extended Entities (Card, VID, Bank Account, PIN, DOB, Voter ID, Passport, Vehicle) ---
    DocumentTemplate(
        domain="bank_statement",
        language="en",
        body=(
            "Card Statement | Card No: {ent:CARD_NUMBER} | Bank Account: {ent:BANK_ACCOUNT}\n"
            "Branch IFSC: {ent:IFSC} | Statement Date: {neg:date} | "
            "Batch: {neg:non_card_16digit} | Ref: {neg:ref_code_8}"
        ),
    ),
    DocumentTemplate(
        domain="kyc_form",
        language="en",
        body=(
            "KYC Extended Profile | DOB: {ent:DOB} | PIN Code: {ent:PIN_CODE}\n"
            "Aadhaar VID: {ent:AADHAAR_VID} | Voter ID: {ent:VOTER_ID}\n"
            "Passport: {ent:PASSPORT} | Vehicle RC: {ent:VEHICLE_REG}"
        ),
    ),
    DocumentTemplate(
        domain="kyc_form",
        language="hi",
        body=(
            "विस्तृत केवाईसी | जन्म तिथि: {ent:DOB} | पिन कोड: {ent:PIN_CODE}\n"
            "वर्चुअल आईडी: {ent:AADHAAR_VID} | मतदाता पहचान: {ent:VOTER_ID}\n"
            "पासपोर्ट: {ent:PASSPORT} | वाहन नंबर: {ent:VEHICLE_REG}"
        ),
    ),
    DocumentTemplate(
        domain="support_chat",
        language="hinglish",
        body=(
            "User: Mera debit card {ent:CARD_NUMBER} block ho gaya, "
            "account {ent:BANK_ACCOUNT} aur PIN code {ent:PIN_CODE} hai.\n"
            "Agent: DOB {ent:DOB}, Voter ID {ent:VOTER_ID} aur vehicle {ent:VEHICLE_REG} "
            "verify ho gaya. Ticket {neg:ref_code_8} aur ref {neg:non_card_16digit} closed."
        ),
    ),
)
