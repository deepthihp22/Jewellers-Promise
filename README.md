# TolaTwin – Jewellers Promise

### A Digital Trust and Quality Inspection Platform for the Jewellery Industry

TolaTwin is a digital platform designed to improve trust, accuracy and transparency in jewellery manufacturing and sales. It uses 3D CAD models, digital inspection and evidence-based verification to help jewellery businesses compare designs with manufactured products and check whether they meet the required specifications.

The platform aims to reduce manual inspection errors, improve product quality and give jewellers a clearer way to verify the products they manufacture and sell.

---

## 1. The Problem

The jewellery industry depends heavily on accuracy, quality and customer trust. However, many jewellery businesses still face challenges when checking whether a finished product matches its original design and promised specifications.

Some of the major problems are:

### 1.1 Difference Between Design and Final Product

A jewellery item may look similar to its approved design but still have small differences in shape, dimensions or structure.

Without a proper comparison between the original CAD design and the manufactured product, these differences can be difficult to identify.

### 1.2 Incorrect Weight and Volume

The actual volume and weight of a jewellery item are important when determining its value.

Manual calculations and incomplete inspection processes can make it difficult to identify differences between the expected and actual product measurements.

### 1.3 Lack of Material Verification

Customers rely on jewellers to provide the correct metal type and purity.

However, checking the physical composition of a metal requires proper verification methods and supporting evidence. A product's appearance alone cannot confirm its actual metal composition.

### 1.4 Limited Digital Inspection

Traditional inspection methods often depend on manual measurements and separate records.

This makes it difficult to maintain a clear digital history of product specifications, inspection results and supporting documents.

### 1.5 Lack of Transparency and Trust

When product specifications, manufacturing details and verification records are not properly maintained, it becomes harder for jewellers to demonstrate that a product meets its promised specifications.

---

## 2. Our Solution

TolaTwin addresses these challenges through a digital jewellery inspection platform built around 3D Digital Twins and a Three-Lock inspection approach.

A Digital Twin is a digital representation of a physical jewellery product. By using CAD models, the platform aims to compare the approved design with the manufactured product and evaluate important quality parameters.

The Three-Lock approach separates inspection into three areas:

1. Shape Lock – Checks whether the manufactured product matches its approved design.
2. Volume Lock – Checks whether the product's actual volume matches its expected specifications.
3. Metal Lock – Tracks the expected metal type, purity and supporting verification evidence.

Together, these checks provide a structured way to evaluate product quality and maintain inspection records.

---

## 3. Key Features

### 3.1 3D Digital Twin

The 3D Digital Twin workspace provides a digital view of jewellery CAD models.

Key capabilities include:

- Upload and view supported CAD and STL models.
- Visualize jewellery designs in a 3D environment.
- Inspect the geometry of uploaded models.
- View the model from different angles.
- Use the digital model as a reference for inspection.
- Keep the approved design separate from the manufactured model.

The purpose is to make jewellery inspection easier to understand through 3D visualization instead of relying only on flat images or manual descriptions.

### 3.2 CAD Model Upload

The platform supports uploading CAD/STL models for digital inspection.

The uploaded model can be used to represent the approved jewellery design or the manufactured product.

The inspection workflow distinguishes between:

- **CAD Master Model:** The approved design or reference model.
- **As-Made Model:** The model representing the manufactured product.

Comparing these two models helps identify differences between the intended design and the actual geometry.

### 3.3 Three-Lock Inspection System

The Three-Lock system is the central inspection concept of TolaTwin.

Each lock evaluates a different aspect of the jewellery product.

#### A. Shape Lock

Shape Lock focuses on dimensional and geometric accuracy.

It compares the approved CAD Master Model with the As-Made Model.

The inspection can evaluate:

- Differences in geometry.
- Surface deviations.
- Maximum dimensional deviation.
- Mean deviation.
- RMS deviation, where supported.
- Whether the measured differences are within the configured tolerance.

**Goal:** Identify whether the manufactured product matches the approved design within the permitted dimensional tolerance.

#### B. Volume Lock

Volume Lock focuses on the volume of the jewellery product.

It uses valid 3D geometry to calculate the actual volume and compare it with the expected volume.

The inspection considers:

- Actual calculated volume.
- Expected volume from the approved job specification.
- Permitted volume deviation.
- Mesh integrity.
- Whether the geometry is suitable for reliable volume calculation.

A valid, watertight mesh is important for reliable enclosed-volume calculations.

**Goal:** Identify whether the actual product volume is within the permitted range.

#### C. Metal Lock

Metal Lock focuses on material information and physical verification evidence.

It records information such as:

- Expected metal type.
- Expected purity.
- Material certificates.
- Assay reports.
- Other supporting verification evidence.

An important distinction is that a CAD model can describe geometry, but it cannot independently prove the physical composition or purity of the metal.

Metal verification must therefore rely on suitable physical testing and supporting evidence.

**Goal:** Maintain a reliable record of the expected material specifications and their verification status.

### 3.4 Inspection Setup

Inspection Setup is intended to provide a central place for shopkeepers to configure the requirements before running Three-Lock inspection.

The workflow is designed around three sections:

- Shape Lock configuration: Upload the approved CAD Master and As-Made models and select dimensional tolerance.
- Volume Lock configuration: Calculate actual volume, provide expected volume and configure permitted deviation.
- Metal Lock configuration: Select expected metal type, enter purity and upload material certificates or assay reports.

The configuration and supporting evidence are intended to be saved securely and connected to the existing inspection backend.

### 3.5 Inspection Results

The Three-Lock workflow uses three separate inspection outcomes:

| Status | Meaning |
|---|---|
| PASS | Available evidence and measurements satisfy the configured requirements. |
| FAIL | A measured result does not satisfy the configured requirements. |
| AWAITING DATA | Required models, measurements or verification evidence are missing. |

Each result should include its actual measurements, applicable tolerances and reason for the outcome.

The system must not generate measurements that were never calculated or mark a lock as passed when the required evidence is missing.

---

## 4. Technology Stack

TolaTwin uses a modern web application architecture.

| Technology | Purpose |
|---|---|
| Next.js 14 | Frontend application framework |
| React 18 | User interface development |
| TypeScript | Type-safe frontend development |
| Supabase | Backend platform and database integration |
| PostgreSQL | Structured data storage |
| Supabase Authentication | User authentication, where configured |
| Supabase Storage | File storage integration for protected project assets |
| Backend API | Business logic, inspection processing and data operations |
| CAD/STL processing | 3D model handling and geometry inspection |
| Vercel | Frontend deployment and hosting |
| Git and GitHub | Version control and collaboration |

The existing backend is maintained separately from the Next.js frontend. Its framework and deployment environment should be configured according to the backend implementation in the repository.

---

## 5. System Architecture

The application follows a frontend, backend and database architecture.

```text
                 SHOPKEEPER
                      |
                      v
              TOLATWIN FRONTEND
                 Next.js
                      |
                      v
                BACKEND API
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
      CAD Model   Three-Lock   Inspection
      Processing  Calculations  Management
          |           |           |
          +-----------+-----------+
                      |
                      v
                SUPABASE
          +-----------+-----------+
          |           |           |
          v           v           v
       PostgreSQL  File Storage  Authentication
          |
          v
       Inspection Records
```

### How the workflow operates

1. The shopkeeper signs in.
2. The shopkeeper opens the 3D Digital Twin workspace.
3. A supported CAD/STL model is uploaded.
4. The backend validates and processes the model.
5. The inspection configuration provides the required reference models, tolerances and supporting evidence.
6. The Three-Lock backend evaluates the available information.
7. Inspection results are stored and displayed in the application.

---

## 6. Database and File Management

The platform uses Supabase and PostgreSQL for structured application data.

The database is intended to maintain information such as:

- Shopkeeper accounts and associated shop information.
- Product and CAD model references.
- Inspection configurations.
- Expected product specifications.
- Inspection results.
- Verification status.
- Supporting evidence references.

CAD models and supporting documents should be stored in protected storage rather than exposed through public file links.

Access to inspection records and files must be restricted to the appropriate authenticated shop.

---

## 7. Security and Authentication

TolaTwin is designed for authenticated shopkeepers.

Important security considerations include:

- Shopkeeper authentication.
- Protected application routes.
- Secure session handling.
- Shop-level data isolation.
- Protected access to CAD models and documents.
- Backend authorization for sensitive operations.
- Environment variables for application credentials.
- No exposure of private API keys or Supabase service-role credentials in frontend code.

Only authorized users should be able to access their shop's private information and inspection records.

---

## 8. Deployment

The frontend is designed to be deployed using Vercel.

The backend API must also be deployed and made accessible through its production URL.

The production frontend must use the correct backend API URL and production Supabase configuration.

### Deployment requirements

- Deploy the frontend to Vercel.
- Deploy the backend API to a suitable hosting environment.
- Configure production environment variables.
- Configure backend CORS to allow the deployed frontend domain.
- Verify Supabase authentication and database connectivity.
- Verify protected file storage access.
- Test registration, login and inspection API requests after deployment.

A successful frontend deployment alone does not guarantee that the backend services are connected.

---

## 9. Project Objectives

The main objectives of TolaTwin are:

1. Improve jewellery quality inspection through digital tools.
2. Compare approved CAD designs with manufactured product geometry.
3. Calculate and validate product volume using suitable 3D geometry.
4. Maintain material specifications and physical verification
