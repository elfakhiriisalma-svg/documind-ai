import {
  ArrowRight,
  ScanText,
  Tags,
  Braces,
  Workflow,
  FolderOpen,
  ChartNoAxesCombined,
  ShieldCheck,
  Check,
  FileText,
  Upload,
  Eye,
  Download,
} from "lucide-react";
import { Brand, Link, ThemeButton } from "./ui";

export const services = [
  {
    icon: ScanText,
    title: "Intelligent OCR",
    text: "Read scanned pages, images and digital PDFs with local Tesseract and PyMuPDF.",
    value: "Reduce repetitive transcription.",
    to: "/app/process",
    status: "Available",
  },
  {
    icon: Tags,
    title: "Document classification",
    text: "Predict five supported categories and inspect confidence or an unknown decision.",
    value: "Triage documents with visible uncertainty.",
    to: "/app/documents",
    status: "Available",
  },
  {
    icon: Braces,
    title: "Structured extraction",
    text: "Find dates, references, names and amounts, with exact source-text evidence.",
    value: "Make information reusable and reviewable.",
    to: "/app/documents",
    status: "Available",
  },
  {
    icon: Workflow,
    title: "Workflow automation",
    text: "Queue processing with durable checkpoints and retries. External connectors require setup.",
    value: "Keep technical processing moving.",
    to: "/app/automation",
    status: "Local worker available",
  },
  {
    icon: FolderOpen,
    title: "Document management",
    text: "Search, filter, review, export and reversibly archive your own documents.",
    value: "Keep originals and decisions together.",
    to: "/app/documents",
    status: "Available",
  },
  {
    icon: ChartNoAxesCombined,
    title: "Analytics & reporting",
    text: "Inspect saved processing activity, category distribution and extraction durations.",
    value: "Measure operations without invented accuracy.",
    to: "/app/analytics",
    status: "Available",
  },
];
export default function Landing() {
  return (
    <div className="landing">
      <nav className="public-nav" aria-label="Main navigation">
        <Link to="/">
          <Brand />
        </Link>
        <div className="nav-links">
          <a href="#features">Features</a>
          <a href="#how-it-works">How it works</a>
          <a href="#use-cases">Use cases</a>
          <a href="#security">Security</a>
        </div>
        <div className="nav-actions">
          <ThemeButton />
          <Link to="/signin" className="quiet-link">
            Sign in
          </Link>
          <Link to="/signup" className="button primary">
            Get started
            <ArrowRight size={15} />
          </Link>
        </div>
      </nav>
      <main>
        <section className="hero wrap">
          <div className="hero-copy">
            <span className="pill">
              <span className="dot" />
              Intelligent document processing
            </span>
            <h1>
              Turn documents
              <br />
              into <span>intelligence.</span>
            </h1>
            <p className="hero-description">
              Read, classify and transform your documents into structured
              information. One local workspace, with people in control of the
              final result.
            </p>
            <div className="button-row">
              <Link to="/signup" className="button primary">
                Get started
                <ArrowRight size={18} />
              </Link>
              <a className="button secondary" href="#features">
                Explore features
              </a>
            </div>
            <div className="hero-proof">
              <span>
                <Check size={15} />
                No paid AI API
              </span>
              <span>
                <Check size={15} />
                Local processing
              </span>
              <span>
                <Check size={15} />
                Human approval
              </span>
            </div>
          </div>
          <div
            className="product-preview"
            aria-label="Illustrative preview of the document analysis interface"
          >
            <div className="preview-top">
              <Brand />
              <span className="badge pending">Interface preview</span>
            </div>
            <div className="preview-body">
              <div className="preview-side">
                <span className="selected">
                  <FolderOpen size={18} />
                </span>
                <ScanText size={18} />
                <Workflow size={18} />
                <ChartNoAxesCombined size={18} />
              </div>
              <div className="preview-content">
                <div className="preview-heading">
                  <div>
                    <small>DOCUMENT ANALYSIS</small>
                    <h3>Example invoice</h3>
                  </div>
                  <FileText className="purple" />
                </div>
                <div className="mini-pipeline">
                  <span>
                    <Check size={12} />
                    Text
                  </span>
                  <span>
                    <Check size={12} />
                    Category
                  </span>
                  <span>
                    <Eye size={12} />
                    Review
                  </span>
                </div>
                <div className="preview-field">
                  <span>Reference</span>
                  <strong>Visible source evidence</strong>
                </div>
                <div className="preview-field">
                  <span>Amount</span>
                  <strong>Verify before approval</strong>
                </div>
                <div className="preview-review">
                  <ShieldCheck size={19} />
                  <div>
                    <strong>Your decision matters</strong>
                    <p>Inspect, correct, then approve.</p>
                  </div>
                </div>
                <div className="preview-export">
                  <Download size={14} />
                  JSON & CSV exports<span>After your review</span>
                </div>
              </div>
            </div>
            <div className="preview-caption">
              Illustrative document · No customer data or accuracy claim
            </div>
          </div>
        </section>
        <section className="value-strip">
          <div className="wrap value-grid">
            <div>
              <strong>Less copying.</strong>
              <p>Extract text and reusable fields.</p>
            </div>
            <div>
              <strong>More context.</strong>
              <p>Keep the evidence behind each value.</p>
            </div>
            <div>
              <strong>Clear decisions.</strong>
              <p>Separate predictions from approvals.</p>
            </div>
          </div>
        </section>
        <section id="features" className="wrap section">
          <span className="eyebrow">One coherent workspace</span>
          <h2>
            From files to information
            <br />
            you can inspect.
          </h2>
          <p className="section-description">
            Replace scattered manual steps with a traceable processing pipeline.
            Every capability below is connected to the application.
          </p>
          <div className="feature-grid">
            {services.map((s) => (
              <article className="card feature" key={s.title}>
                <span className="feature-icon">
                  <s.icon size={22} />
                </span>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
                <span className="availability">
                  <span className="dot" />
                  {s.status}
                </span>
              </article>
            ))}
          </div>
        </section>
        <section className="workflow-section" id="how-it-works">
          <div className="wrap section">
            <span className="eyebrow">How it works</span>
            <h2>A clear path for every document.</h2>
            <div className="steps">
              {[
                ["Upload", "PDF, PNG or JPEG"],
                ["Read", "Digital text or OCR"],
                ["Classify", "Category or abstention"],
                ["Extract", "Fields with evidence"],
                ["Validate", "Explicit human review"],
                ["Export", "JSON, CSV or configured ingress"],
              ].map(([name, desc], i) => (
                <div className="step" key={name}>
                  <span>{String(i + 1).padStart(2, "0")}</span>
                  <h3>{name}</h3>
                  <p>{desc}</p>
                </div>
              ))}
            </div>
            <p className="muted">
              Queued steps can run automatically. Approval and exports remain
              manual; external business actions require their own configured
              integration.
            </p>
          </div>
        </section>
        <section id="use-cases" className="wrap section">
          <span className="eyebrow">Practical use cases</span>
          <h2>
            Built around the documents
            <br />
            your teams already handle.
          </h2>
          <div className="use-grid">
            {[
              [
                "Invoices",
                "Inspect supplier, reference, dates, total and currency.",
              ],
              [
                "Contracts",
                "Review parties, references, dates and available amounts.",
              ],
              [
                "Certificates",
                "Identify issuer, recipient and available certificate details.",
              ],
              [
                "Administrative forms",
                "Extract explicit label/value pairs and review missing entries.",
              ],
            ].map(([name, text]) => (
              <div className="use-case" key={name}>
                <FileText size={20} />
                <div>
                  <h3>{name}</h3>
                  <p>{text}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="alert">
            Supported schemas are limited and classification is fallible.
            Arbitrary enterprise layouts, CV parsing, accounting decisions and
            payment execution are not advertised as available.
          </div>
        </section>
        <section className="wrap security-section" id="security">
          <div>
            <span className="eyebrow">Security with clear boundaries</span>
            <h2>
              Your documents.
              <br />
              Your workspace.
            </h2>
            <p>
              Invitation-only access, server-side document ownership, revocable
              sessions and a separate automation capability.
            </p>
            <Link to="/signin" className="text-link">
              Open your workspace
              <ArrowRight size={17} />
            </Link>
          </div>
          <div className="security-list">
            {[
              "Password hashing with Argon2id",
              "HttpOnly sessions and CSRF validation",
              "Protected uploads and ownership checks",
              "Separate human decisions and audit events",
            ].map((s) => (
              <div key={s}>
                <ShieldCheck size={20} />
                {s}
              </div>
            ))}
            <p className="muted">
              Academic prototype with production-oriented controls. No
              compliance certification is claimed. HTTPS and operational
              hardening are required for deployment.
            </p>
          </div>
        </section>
        <section className="wrap bottom-cta">
          <div>
            <h2>Make every document easier to work with.</h2>
            <p>Request an invitation from your workspace administrator.</p>
          </div>
          <Link to="/signup" className="button primary">
            Get started
            <ArrowRight size={18} />
          </Link>
        </section>
      </main>
      <footer className="wrap">
        <Brand />
        <p>Local document intelligence. Verifiable decisions.</p>
        <div>
          <a href="#features">Product</a>
          <a href="#security">Privacy & security</a>
          <Link to="/signin">Sign in</Link>
        </div>
        <small>
          DocuMind AI · Academic engineering project · No customer or
          certification claims
        </small>
      </footer>
    </div>
  );
}
