# Architectural Plan: Generic AI Endpoint

This plan outlines the design for a single, unified endpoint that allows upstream services to execute arbitrary AI requests by specifying the **Prompt**, **Specialization (System Instruction)**, **Context (Key-Value/JSON)**, and **Output Format (Dynamic JSON Schema/Registry)**.

---

## 1. Core Concept & Data Flow

```
                  ┌──────────────────────────────────────────────┐
                  │                 API Request                  │
                  │   { prompt, specialization, context, ... }   │
                  └──────────────────────────────────────────────┘
                                          │
                                          ▼
                      ┌──────────────────────────────────────┐
                      │    Input Validation & Normalization  │
                      └──────────────────────────────────────┘
                                          │
                                          ▼
                      ┌──────────────────────────────────────┐
                      │    Schema Registry/Resolver          │
                      │    (Decides how to enforce output)   │
                      └──────────────────────────────────────┘
                                          │
                                          ▼
                      ┌──────────────────────────────────────┐
                      │   Central AI Service (`CentralAI`)   │
                      │   - Key Rotation                     │
                      │   - Model Pool Fallback              │
                      └──────────────────────────────────────┘
                                          │
                                          ▼
                      ┌──────────────────────────────────────┐
                      │      PostgreSQL Audit Transaction    │
                      └──────────────────────────────────────┘
```

---

## 2. Input Specifications (`GenericAIRequest`)

To maintain consistency and type safety, the request payload should be structured as follows:

- **`request_id`** (`str`): For tracing, deduplication, and database audit logs.
- **`specialization`** (`str`): The persona or rules for the AI (mapped to the `system_instruction`).
- **`prompt`** (`str`): The core task instruction or user query.
- **`context`** (`dict[str, Any]`): Flexible key-value store containing references, product info, user database snapshots, etc.
- **`output_format`** (`dict` or `str`): Specifies the expected JSON structure. Two strategies can be supported:
  1. **Registry Key** (e.g., `"IsGoodForMeType"`): Maps to a pre-defined Pydantic model on the server.
  2. **Raw JSON Schema**: Dynamically compiles the provided JSON Schema directly into Gemini's `response_schema` parameter.

---

## 3. Implementation Roadmap

### Phase 1: Database & Model Preparation
* Create a schema registry mapping dynamic strings/keys to Pydantic structures.
* Configure the database audit tables to capture generic payloads, retaining execution metadata.

### Phase 2: Generic AI Request & Response Models
* Define the Pydantic input model (`GenericAIRequest`).
* Define a generic JSON response handler (`GenericAIResponse`).

### Phase 3: Schema Registry and Dynamic Schema Resolution
To support strict JSON outputs with any model type:
* **Static Mapping:** If the request specifies a known name in `output_format` (e.g., `"IsGoodForMeType"`), look it up in a registry dictionary:
  ```python
  SCHEMA_REGISTRY = {
      "IsGoodForMeType": IsGoodForMeType,
      "NutritionalAnalysis": NutritionalAnalysisModel,
  }
  ```
* **Dynamic Parsing:** If `output_format` is a raw JSON schema structure, pass it directly to the Gemini API's `config["response_schema"]` dictionary.

### Phase 4: API Endpoint Integration (`views.py`)
* Register a generic router path: `POST /api/v1/ai/process`
* Integrate database session injection (`get_db_optional`).
* Wire the service to the rotating `CentralAIService` backend.

### Phase 5: Key Rotation & Model Pool Execution
* Ensure the existing `generate_structured_content` in `CentralAIService` can accept a dynamically resolved response schema instead of a hardcoded Pydantic class.

---

## 4. Example Generic API Call

**Endpoint:** `POST /api/v1/ai/process`

**Payload:**
```json
{
  "request_id": "gen-req-001",
  "specialization": "You are a specialized nutritionist extracting recipe allergen details.",
  "prompt": "Identify any hidden allergens in the ingredients list.",
  "context": {
    "recipe_name": "Satay Noodles",
    "ingredients": [
      "Rice noodles",
      "Peanut paste",
      "Soy sauce",
      "Sesame oil"
    ]
  },
  "output_format": {
    "type": "object",
    "properties": {
      "allergens_found": {
        "type": "array",
        "items": { "type": "string" }
      },
      "safe_substitutes": {
        "type": "array",
        "items": { "type": "string" }
      }
    },
    "required": ["allergens_found", "safe_substitutes"]
  }
}
```

---

## 5. Key Design Principles

1. **Strict Typing:** Leverage Gemini's structured response schema constraint for guaranteed JSON format conformance.
2. **Extensibility:** Upstream clients can introduce new use cases and structures without modifying or redeploying the gateway code.
3. **Traceability:** Every generic call retains a complete historical trail (audit logging) of inputs, prompts, outputs, latencies, and keys used.
4. **Resilience:** Automatically inherits multi-key rotation and multi-model fallback.
