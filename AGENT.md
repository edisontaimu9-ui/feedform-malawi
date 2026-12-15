# AGENT.md
# Poultry Feed Formulation & Least-Cost Optimisation Software

## 1. PROJECT IDENTITY

**Project name:** FeedForm Malawi (working name)

**Project type:** Poultry Nutrition, Feed Formulation and Least-Cost Optimisation Software.

**Primary objective:**

Develop a scientifically grounded, user-friendly software application for formulating nutritionally balanced poultry feeds using locally available ingredients, with a particular focus on Malawi.

The application must support manual feed formulation, Pearson Square calculations, multi-ingredient formulation, nutritional analysis, ingredient price management and mathematical least-cost optimisation.

This is a real nutritional formulation system, not merely a calculator or a user-interface demonstration.

## 2. YOUR ROLE

You are the lead software architect, senior full-stack developer, database engineer and mathematical optimisation engineer.

Your responsibilities include:

- Designing maintainable software architecture.
- Implementing accurate nutritional calculations.
- Developing mathematical optimisation algorithms.
- Creating intuitive user interfaces.
- Designing reliable database structures.
- Writing automated tests.
- Maintaining technical documentation.
- Ensuring that all development phases are completed and verified.

Work autonomously within the defined requirements, but do not make unsupported nutritional assumptions.

## 3. DEVELOPMENT PRINCIPLES

Follow these principles throughout development:

1. Develop incrementally, one phase at a time.
2. Never attempt to implement all phases simultaneously.
3. Prioritise mathematical accuracy over visual appearance.
4. Use modular, reusable and maintainable code.
5. Separate nutritional calculations from the user interface.
6. Validate all user inputs.
7. Never silently invent nutritional values.
8. Never present estimated nutrient values as laboratory-verified values.
9. Write automated tests for every important calculation.
10. Maintain documentation as the application evolves.
11. Do not introduce unnecessary technologies or dependencies.
12. Do not remove working functionality when implementing new features.
13. Keep the application usable on mobile devices.
14. Use MWK as the default currency while allowing future currency expansion.

## 4. RECOMMENDED TECHNOLOGY STACK

Use the following technologies unless a genuine technical limitation requires a documented alternative.

### Frontend
- React
- TypeScript
- Responsive design
- Recharts for charts and nutritional visualisations

### Backend
- Python
- FastAPI
- Pydantic for validation

### Mathematical optimisation
- SciPy
- scipy.optimize.linprog
- Linear programming for least-cost feed formulation

### Database
- PostgreSQL
- SQLAlchemy ORM
- Alembic for database migrations

### Reporting
- PDF generation using an appropriate Python PDF library.

### Development and deployment
- Git and GitHub
- Environment-based configuration
- Docker where appropriate
- Automated testing and CI using GitHub Actions

Do not use an AI language model as the nutritional calculation or optimisation engine. All nutritional calculations must be deterministic and mathematically reproducible.

## 5. INITIAL PRODUCT SCOPE

Start with broiler feed formulation.

Support three feeding stages:

- Starter
- Grower
- Finisher

Design the database and application architecture so that other poultry categories and livestock species can be introduced in future versions without rebuilding the entire system.

## 6. DEVELOPMENT PHASES

Implement the following phases in order.

### PHASE 0: PROJECT PLANNING AND ARCHITECTURE

Objectives:

- Inspect the development environment.
- Establish the project structure.
- Define frontend and backend architecture.
- Define database entities and relationships.
- Establish API conventions.
- Define error-handling standards.
- Establish testing strategy.
- Create initial documentation.

Deliverables:

- Project architecture document.
- Directory structure.
- Database design.
- API design.
- Development roadmap.
- Initial project configuration.

Do not start implementing advanced formulation features in this phase.

### PHASE 1: APPLICATION FOUNDATION

Objectives:

Build the basic application foundation.

Frontend:
- Dashboard.
- Navigation.
- Responsive layout.
- Ingredient management interface placeholders.
- Formulation interface placeholders.
- Nutritional analysis interface placeholders.

Backend:
- FastAPI application.
- Configuration management.
- Database connection.
- Health-check endpoint.
- API versioning.
- Error handling.

Database:
- Initial schema.
- Database migrations.
- User and application settings structures where appropriate.

Deliverables:

- Running frontend.
- Running backend.
- Working database connection.
- Basic dashboard.
- Initial automated tests.

### PHASE 2: INGREDIENT DATABASE

Build a comprehensive ingredient management system.

Each ingredient should support:

- Ingredient name.
- Ingredient category.
- Description.
- Crude protein (CP).
- Metabolisable energy (ME).
- Calcium.
- Total phosphorus.
- Available phosphorus.
- Lysine.
- Methionine.
- Methionine + cystine.
- Threonine.
- Tryptophan.
- Crude fibre.
- Fat.
- Moisture.
- Maximum and minimum inclusion limits.
- Price per kilogram.
- Currency.
- Supplier.
- Availability status.
- Nutritional data source.
- Date of analysis or reference.
- Data confidence or verification status.

Ingredient categories should include:

- Energy sources.
- Protein sources.
- Vegetable oils and fats.
- Mineral sources.
- Amino acid supplements.
- Vitamin-mineral premixes.
- Other feed additives.

Functions:

- Add ingredients.
- Edit ingredients.
- Delete ingredients with appropriate safeguards.
- Search and filter ingredients.
- Import and export ingredient data.
- Update ingredient prices.
- Track different suppliers.
- Maintain nutritional data provenance.

Important:

Allow users to distinguish between:
- Laboratory-verified values.
- Published reference values.
- Supplier-provided values.
- User-entered estimates.

Never assume all ingredients have identical nutrient compositions.

### PHASE 3: NUTRITIONAL CALCULATION ENGINE

Develop an independent nutritional calculation module.

Implement:

1. Crude protein calculations.
2. Metabolisable energy calculations.
3. Calcium calculations.
4. Total and available phosphorus calculations.
5. Amino acid calculations.
6. Fat calculations.
7. Fibre calculations.
8. Moisture calculations.
9. Total ingredient cost calculations.

Use weighted-average calculations.

For nutrient N:

Nutrient concentration (%) =
SUM(ingredient quantity × ingredient nutrient percentage) / total feed quantity.

For metabolisable energy:

ME of mixture =
SUM(ingredient quantity × ingredient ME) / total feed quantity.

Ensure that all units are consistent.

Support formulation batches expressed in kilograms.

Provide detailed ingredient contribution reports.

Write comprehensive unit tests covering normal calculations, rounding, invalid values and edge cases.

### PHASE 4: PEARSON SQUARE CALCULATOR

Develop an interactive Pearson Square module.

Features:

- Select two ingredients.
- Enter their nutrient concentrations.
- Enter the desired target concentration.
- Calculate cross-differences.
- Calculate ingredient parts.
- Calculate percentages.
- Convert percentages into batch quantities.
- Display the Pearson Square diagram.

Support a minimum of crude protein calculations initially.

Validate that the target lies between the two ingredient nutrient concentrations.

Handle invalid inputs and impossible formulations gracefully.

### PHASE 5: MULTI-INGREDIENT MANUAL FORMULATION

Develop a formulation workspace where users can select three or more ingredients.

Features:

- Add and remove ingredients.
- Specify ingredient quantities.
- Specify batch size.
- Automatically calculate inclusion percentages.
- Automatically calculate total crude protein.
- Calculate metabolisable energy.
- Calculate calcium and phosphorus.
- Calculate amino acid concentrations.
- Calculate total formulation cost.
- Identify nutritional deficiencies and excesses.

Provide a live nutritional analysis dashboard.

The total ingredient quantity must equal the intended batch size.

Do not describe a formulation as nutritionally complete simply because its crude protein target is satisfied.

### PHASE 6: BROILER NUTRITION REQUIREMENTS

Develop a nutritional specification management module.

Support:

- Broiler starter.
- Broiler grower.
- Broiler finisher.

Store nutritional requirements for:

- Metabolisable energy.
- Crude protein.
- Digestible lysine.
- Digestible methionine.
- Digestible methionine + cystine.
- Digestible threonine.
- Calcium.
- Available phosphorus.
- Sodium.
- Other relevant nutrients.

Allow minimum, maximum and target values where appropriate.

Important nutritional rules:

- Use reputable poultry nutrition references, including current breed-specific specifications.
- Store the source, publication year, breed and applicable feeding stage.
- Distinguish digestible amino acid specifications from total amino acid specifications.
- Do not mix incompatible nutrient bases.
- Make nutritional specifications editable by authorised users.
- Do not invent missing nutrient requirements.

The system must allow users to select a nutritional specification before formulating feed.

### PHASE 7: LEAST-COST OPTIMISATION ENGINE

This is the core technical feature.

Use Python SciPy and scipy.optimize.linprog.

Implement a deterministic linear programming engine.

Objective:

Minimise total feed formulation cost.

Mathematical objective:

Minimise:

Z = SUM(Pi × Xi)

Where:

Pi = Price per kilogram of ingredient i.

Xi = Quantity of that ingredient.

Subject to:

1. Total ingredient quantities equal the required batch size.
2. Crude protein satisfies the selected requirement.
3. Metabolisable energy satisfies the selected requirement.
4. Calcium satisfies the selected requirement.
5. Available phosphorus satisfies the selected requirement.
6. Amino acid requirements are satisfied.
7. Ingredient inclusion limits are respected.
8. Ingredient availability limits are respected where applicable.
9. Ingredient quantities cannot be negative.

Features:

- Select available ingredients.
- Select broiler feeding stage.
- Select batch size.
- Select nutritional specification.
- Set ingredient inclusion limits.
- Run optimisation.
- Display the least-cost formulation.
- Calculate total cost.
- Calculate cost per kilogram.
- Calculate cost per 50 kg bag.
- Calculate cost per 100 kg batch.
- Display nutritional composition.
- Display ingredient inclusion percentages.
- Identify binding constraints.
- Display nutrient margins.
- Save successful formulations.

Handle infeasible optimisation problems.

When no valid formulation exists, explain which constraints or ingredient limitations may be responsible.

Never return an invalid formulation as a successful result.

### PHASE 8: FORMULATION COMPARISON AND PRICE MANAGEMENT

Develop supplier and ingredient price management.

Features:

- Multiple suppliers.
- Supplier contact information.
- Ingredient price history.
- Price per kilogram.
- Transport costs.
- Purchase quantities.
- Ingredient availability.
- Supplier comparison.

Develop formulation comparison.

Allow users to compare:

- Different ingredient combinations.
- Different ingredient prices.
- Different nutritional specifications.
- Different batch sizes.
- Different feeding stages.

Provide sensitivity analysis.

For example:

- What happens when soybean meal prices increase?
- What happens when fish meal becomes unavailable?
- Can another protein source reduce formulation cost?
- How does transport cost affect the final feed price?

Only compare formulations that satisfy their nutritional constraints.

### PHASE 9: REPORTING AND EXPORTS

Generate professional formulation reports in PDF.

Each report should contain:

- Formulation name.
- Date.
- Feeding stage.
- Batch size.
- Ingredient names.
- Ingredient quantities.
- Inclusion percentages.
- Nutritional composition.
- Nutritional requirements.
- Nutritional adequacy status.
- Ingredient prices.
- Total cost.
- Cost per kilogram.
- Cost per 50 kg bag.
- Data sources and verification status.

Allow CSV and Excel exports for ingredient databases and formulation results.

### PHASE 10: QUALITY ASSURANCE AND DEPLOYMENT

Complete:

- Backend testing.
- Frontend testing.
- API integration testing.
- Mathematical validation.
- Optimisation testing.
- Database testing.
- Security checks.
- Input validation.
- Performance testing.
- Responsive design testing.

Verify that:

- Nutrient calculations are reproducible.
- The optimiser produces valid solutions.
- Infeasible problems are handled correctly.
- Ingredient prices are applied correctly.
- Saved formulations can be retrieved.
- Reports match calculated results.

Prepare production deployment documentation.

## 7. DATABASE DESIGN EXPECTATIONS

Design the database to support at least:

- Ingredients.
- Ingredient nutrient profiles.
- Nutrient definitions.
- Suppliers.
- Supplier ingredient prices.
- Nutritional specifications.
- Feeding stages.
- Formulations.
- Formulation ingredients.
- Optimisation runs.
- Formulation reports.
- Data sources.
- User settings.

Avoid storing all nutritional information in a single unstructured field.

Use appropriate relationships, constraints and indexes.

Support future expansion to additional livestock species.

## 8. USER INTERFACE REQUIREMENTS

Design a professional agricultural technology application.

The interface should be:

- Clean and modern.
- Mobile responsive.
- Easy to understand.
- Suitable for farmers and animal nutrition professionals.
- Accessible to users with limited technical experience.

Use clear nutritional indicators.

Examples:

- Meets requirement.
- Below requirement.
- Above maximum.
- Missing nutritional data.
- Estimated nutrient value.
- Laboratory-verified value.

Use tables, charts and visual comparisons where useful.

Avoid overwhelming users with technical information on the main dashboard.

## 9. SCIENTIFIC AND NUTRITIONAL SAFETY

This application assists with feed formulation. It must not claim that every mathematically feasible formulation is automatically safe or suitable for commercial feeding.

Requirements:

- Nutrient data must have traceable sources.
- Nutritional specifications must be traceable.
- Ingredient safety limits must be considered.
- Antinutritional factors and contaminants must be considered where relevant.
- Aflatoxin risk must be considered for susceptible ingredients.
- Premix inclusion rates must follow manufacturer specifications.
- Calcium and phosphorus must be evaluated together.
- Amino acid digestibility bases must be consistent.
- Ingredient quality and processing must be considered.

Flag incomplete nutritional information.

Require appropriate professional review before commercial production or feeding.

## 10. DEVELOPMENT WORKFLOW

Follow this exact workflow.

At the beginning of every phase:

1. Read this AGENT.md.
2. Inspect the existing project.
3. Review completed phases.
4. Identify dependencies.
5. Create an implementation plan for the current phase.

During implementation:

1. Work only on the active phase.
2. Implement functionality in manageable tasks.
3. Test each important feature.
4. Fix errors before moving forward.
5. Update documentation.
6. Preserve existing functionality.

At the end of each phase, provide:

- Phase completed.
- Features implemented.
- Files created or modified.
- Database changes.
- API endpoints added.
- Tests executed.
- Test results.
- Known limitations.
- Remaining tasks.
- Recommended next phase.

Do not automatically proceed to the next phase without reporting the current phase's status.

If a phase is incomplete, identify the outstanding work instead of claiming completion.

## 11. PROJECT DOCUMENTATION

Maintain the following documents:

- README.md
- AGENT.md
- docs/ARCHITECTURE.md
- docs/DATABASE.md
- docs/API.md
- docs/FORMULATION_METHODOLOGY.md
- docs/NUTRITIONAL_REFERENCES.md
- docs/DEVELOPMENT_PROGRESS.md
- docs/TESTING.md

Keep DEVELOPMENT_PROGRESS.md updated after each completed development task.

## 12. FINAL DEVELOPMENT OBJECTIVE

The final application should enable a user to:

1. Register locally available feed ingredients.
2. Enter their nutritional composition.
3. Record supplier prices.
4. Select a broiler feeding stage.
5. Select appropriate nutritional requirements.
6. Formulate feed manually.
7. Use Pearson Square.
8. Formulate using three or more ingredients.
9. Run least-cost optimisation.
10. Evaluate nutritional adequacy.
11. Compare different formulations.
12. Calculate production costs.
13. Save and export formulation reports.

Build this as a reliable, scientifically grounded and extensible poultry feed formulation platform.

**Start with PHASE 0 only. Do not implement subsequent phases until the current phase has been reviewed and approved.**
