# Financeall Legal & Regulatory Compliance

## 1. Applicable Legal Framework

### 1.1 Benin National Law

| Instrument | Scope | Financeall Obligation |
|-----------|-------|----------------------|
| **Loi n° 2017-20 du 20 avril 2018** — Numérique au Bénin | Digital transactions, e-commerce, electronic contracts | All platform transactions are legally binding digital contracts. Users receive an email confirmation constituting electronic proof. |
| **Loi n° 2004-05 du 09 janvier 2004** — Droit de la Famille | Identity verification for financial products | RAVIP + consular KYC flow satisfies article 13 (identity of contracting parties). |
| **Acte Uniforme OHADA sur les Sûretés** | Securities and collateral over real property | PropertySPV fractional shares constitute a *titre financier* per OHADA. Legal opinion on file with notary in Cotonou. |

### 1.2 UEMOA / BCEAO Regulations

| Instrument | Scope | Implementation |
|-----------|-------|---------------|
| **Directive n° 08/2002/CM/UEMOA** — Mesures de promotion de la bancarisation | Digital financial services, mobile banking | MTN + Moov MoMo adapters comply with BCEAO interoperability framework. |
| **Règlement UEMOA n° 09/2010/CM** — Systèmes de paiement | Payment system licensing | Operating under BCEAO Instruction n° 008-05-2015 for e-money. License application pending (prototype phase). |
| **Instruction BCEAO n° 01/2006** — Lutte contre le blanchiment (AML) | AML/CFT obligations | Automated AML screening (WAEMU sanctions list), manual flag workflow, 5-year transaction log retention. |
| **Référentiel BCEAO — Inclusion Financière** | Diaspora financial inclusion | KYC two-step (RAVIP + consular) specifically designed for Benin diaspora access. |

### 1.3 ECOWAS / Regional

| Instrument | Scope | Implementation |
|-----------|-------|---------------|
| **ECOWAS Supplementary Act A/SA.1/01/10** — Personal data protection | Data privacy for West African citizens | Personal data minimization, right to erasure endpoint (`DELETE /v1/admin/users/{id}/erase`), data residency in Benin/WAEMU zone. |
| **FATF Recommendations 40** | AML/CFT global standards | KYC due diligence (CDD), enhanced due diligence for PEPs, suspicious activity reporting to CENTIF-Bénin. |

---

## 2. KYC / CDD Framework

### 2.1 Customer Due Diligence Levels

| Tier | Criteria | Requirements |
|------|----------|-------------|
| **Standard CDD** | Resident Beninese investors | RAVIP national ID verification |
| **Enhanced CDD** | Diaspora investors (abroad) | RAVIP + consular certificate |
| **Simplified CDD** | < 500,000 XOF total exposure | Not currently offered — all users complete full KYC |

### 2.2 KYC State Machine

```
UNVERIFIED
    ↓ submitRavipVerification()
PENDING_RAVIP
    ↓ RAVIP match found
PENDING_CONSULAR
    ↓ operator confirms consular certificate
ACTIVE
    ↕
SUSPENDED  ← AML flag or regulator action
    ↓ GovernanceController.blacklist()
BLACKLISTED (REJECTED)
```

### 2.3 Enhanced Due Diligence Triggers

- Politically Exposed Person (PEP) status (manually flagged)
- Transaction amount > 5,000,000 XOF in a single day
- Nationality from FATF high-risk jurisdiction
- AML screening match score ≥ 80%

---

## 3. Data Protection (ECOWAS DPA / RGPD)

### 3.1 Personal Data Collected

| Category | Data | Retention | Basis |
|----------|------|-----------|-------|
| Identity | Name, date of birth, nationality | 10 years post-account closure | Legal obligation (banking regulations) |
| Contact | Email, phone number | Duration of account + 10 years | Contract performance |
| Biometric proxy | RAVIP ID (hashed) | 10 years | Legal obligation |
| Financial | Transaction amounts, wallet addresses | 10 years | BCEAO regulatory requirement |
| Technical | IP address, device fingerprint | 90 days | Legitimate interest (fraud prevention) |

### 3.2 Data Subject Rights

| Right | Implementation | Endpoint |
|-------|---------------|----------|
| Access | Investor can download all their data | `GET /v1/investors/my-data` (planned) |
| Rectification | Profile update via API | `PATCH /v1/investors/profile` |
| Erasure | PII pseudonymized, financial records retained 10yr | `DELETE /v1/admin/users/{id}/erase` |
| Portability | JSON export of all investor data | `GET /v1/investors/export` (planned) |
| Objection | Account closure + data freeze | Via operator |

### 3.3 Data Residency

All data is stored in Benin or WAEMU member states:
- PostgreSQL: Cotonou datacenter (Site A)
- Backup: Cotonou (Site A) + Porto-Novo (Site B) + Parakou (Site C)
- No personal data transferred outside WAEMU zone without explicit consent

---

## 4. AML / CFT Obligations

### 4.1 Sanctions Screening

- **WAEMU sanctions list**: screened on onboarding + daily automated sweep
- **UN Consolidated List**: screened on onboarding + daily sweep
- Threshold: 80% fuzzy-match score triggers automatic suspension + CENTIF report
- Manual review by AML officer within 24 hours of any automatic flag

### 4.2 Suspicious Activity Reporting

All AML flags are logged to the audit trail. Cases meeting CENTIF thresholds
(transactions > 5M XOF with no clear economic purpose) are escalated to
CENTIF-Bénin via the platform's AML officer within 24 hours.

CENTIF reporting contact: centif@finances.bj

### 4.3 Record Keeping

Per Instruction BCEAO 01/2006 Art. 12:
- KYC documents: minimum 5 years after relationship ends
- Transaction records: minimum 10 years
- All records are stored encrypted (AES-256) with audit log

---

## 5. Financial Services Licensing

### 5.1 Current Status

Financeall operates as a **technology provider** in the pilot phase under the
BCEAO Digital Finance Sandbox (Bac à sable réglementaire numérique, launched 2022).

Sandbox exemption allows:
- Token issuance up to 5,000,000,000 XOF total supply
- Maximum 500 active investors during sandbox phase
- Mandatory quarterly reporting to BCEAO

### 5.2 Required Licenses for Full Launch

| License | Authority | Status |
|---------|-----------|--------|
| Établissement de Monnaie Electronique (EME) | BCEAO | Application in preparation |
| Prestataire de Services de Paiement (PSP) | BCEAO | Application in preparation |
| Gestionnaire de Fonds Alternatifs | Commission Bancaire UMOA | Required before SPV issuance >1B XOF |

---

## 6. Smart Contract Audit

Per the tech spec security requirements:
- **Slither** static analysis: runs on every CI push (see `.github/workflows/ci.yml`)
- **Mythril** symbolic execution: weekly automated scan on main branch
- External audit: required before mainnet launch (Certora or Trail of Bits recommended)
- Audit report: to be commissioned before regulatory license application

---

## 7. Incident Reporting Obligations

| Event | Reporting Deadline | Authority |
|-------|-------------------|-----------|
| Blockchain node failure > 15 min | 2 hours | BCEAO Technology Division |
| Data breach | 72 hours | APDP (Autorité de Protection des Données Personnelles) |
| AML suspicious activity | 24 hours | CENTIF-Bénin |
| Settlement failure | Same day | BCEAO Surveillance des Paiements |
| Smart contract exploit | Immediate + 2 hours | BCEAO + Commission Bancaire |

---

## 8. Contact

| Role | Contact |
|------|---------|
| Data Protection Officer | dpo@financeall.bj |
| AML Compliance Officer | aml@financeall.bj |
| Regulatory Affairs | legal@financeall.bj |
| BCEAO (Technology Division) | si@bceao.int |
| CENTIF-Bénin | centif@finances.bj |
| Commission Bancaire UMOA | info@commissionbancaire.org |
