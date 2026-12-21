# FeedForm Malawi: User Guide

This guide explains how to use FeedForm Malawi to formulate poultry feed. It describes the screens as they are built today. It was written from the screens and the formulation methodology, and it makes no nutritional claims of its own.

**Read this first.** A mix that the software calls feasible is not proven safe. Every result needs review by a qualified person before it is fed commercially. The software never fills in nutritional values for you. Nothing is pre-loaded, and every nutrient value you enter needs a source.

## 1. Signing in and your role

### How do I sign in?
Open the app and enter your username and password. If you do not have an account, choose Request an account on the sign-in page (see the next question). If you cannot sign in, ask an administrator.

### How do I ask for an account?
On the sign-in page choose **Request an account**, enter a username, your name and a password (twice), and send the request. You cannot choose your role. An administrator reviews the request, chooses your role and approves it. Until then you cannot sign in, and sign-in will say the username or password is incorrect. Once approved, sign in with the password you chose. If the username is not available, choose another.

### What is a temporary password?
A new account starts with a temporary password. The first time you sign in you must choose your own password before you can continue.

### What are the password rules?
12 to 128 characters. It must not be your username, and not a very common password. Length matters more than symbols. You can change it later on the Account page.

### What can each role do?
- **Viewer**: reads everything and uses the calculators. Changes nothing.
- **Nutritionist**: also changes data (ingredients, prices, suppliers, specifications, formulations) and runs the optimiser.
- **Administrator**: also manages people and settings, and reads the audit trail.

The menu only shows what your role can open. Buttons you are not allowed to use are hidden or replaced by a note.

## 2. The menu at a glance

| Menu item | What it is for |
|---|---|
| Dashboard | System status. |
| Ingredients | Ingredient database with sourced nutrient values and supplier prices. |
| Suppliers | Suppliers and their contact details. |
| Data sources | The laboratory reports, references and estimates behind your values. |
| Specifications | The nutrient requirements for a feeding stage, with their source. |
| Pearson Square | Blend two ingredients to reach one nutrient target. |
| Formulation | Mix ingredients by hand and see the analysis as you type. |
| Optimiser | Find the cheapest mix that meets your limits. |
| Compare | Compare 2 to 6 saved formulations. |
| Sensitivity | Ask "what if?" of an earlier optimiser run. |
| Reports | Download the report (PDF) or the figures (CSV, Excel) of a saved formulation. |
| Ask FeedForm | Ask how to use the app. |
| Users, Audit trail | Administrators only. |

Reports are downloaded from the Reports page, or from a saved formulation (see section 9).

## 3. Setting up your data

Work in this order. Each step needs the one before it.

1. **Data sources** (what the numbers come from).
2. **Suppliers** (who sells the ingredients).
3. **Ingredients** with nutrient values and prices.
4. **Specifications** (what the feed must contain).

### 3.1 Data sources
Every nutrient value and every specification must cite a source. Four types are kept apart so they are never mistaken for one another:

- **Laboratory analysis**: needs the laboratory name. A sample reference is optional.
- **Published reference**: a table or book, with publisher, year and edition if known.
- **Supplier-provided**: figures from a supplier sheet.
- **User estimate**: your own estimate.

A source's type cannot be changed once nutrient values use it.

### 3.2 Suppliers
Record the supplier name and, if you have them, contact person, phone, email, district, address and notes. You can search the list and show or hide inactive suppliers.

### 3.3 Ingredients

#### How do I add an ingredient?
Open Ingredients and add a new one. Enter the name, category and availability (Available, Limited or Unavailable). Optionally enter:
- **Minimum inclusion (%)**: leave blank if none has been decided.
- **Maximum inclusion (%)**: leave blank if no limit has been recorded. **Blank is not the same as unlimited.** Record the reason for a maximum (for example fibre, anti-nutritional factors, mycotoxin risk or palatability) and cite where possible.
- Description and quality notes.

#### How do I add a nutrient value?
Open the ingredient and add a nutrient value. Choose the nutrient, enter the value (shown with its unit, as fed), and choose its data source. Then set the verification status.

Verification status depends on the source type:

| Source type | Allowed status |
|---|---|
| Laboratory analysis | Unverified or Verified |
| Published reference | Unverified or Verified |
| Supplier-provided | Unverified only. It stays unverified until a laboratory confirms it. |
| User estimate | Estimated only |

For a laboratory source you can also record the analysis date. Tick **Use this value in calculations** to choose which value counts. If another value is already in use, ticking this replaces it. The nutrient of a saved value cannot be changed. Delete the value and add a new one instead.

#### How is a value's trust level shown?
Each value carries a plain label such as "Laboratory-verified", "Published reference (verified)", "Supplier-provided (unverified)" or "Estimated value". Results repeat the weakest label behind their figures.

#### How do I find ingredients with missing data?
On the Ingredients list, filter by Nutrient data: "Missing core nutrients" or "Core nutrients complete". You can also filter by category, availability and active or inactive, and sort by name, category or recently updated. Missing crude protein and energy values show as "Missing".

#### Deactivate or delete?
**Deactivate** hides an ingredient from new formulations and keeps its data. **Delete permanently** removes it. Deactivating is the safer choice.

### 3.4 Prices

#### How do I add or change a price?
Open the ingredient and use the supplier prices panel. Choose the supplier and enter:
- **Price per kg** (required) and currency (MWK is the default).
- **Transport cost per kg** (leave blank for none).
- **Minimum order (kg)** and **Quantity available (kg)**.
- **Availability** (Available, Limited or Unavailable) and the date the price is effective from.

If the supplier already has a price for this ingredient, the old price is closed the day before and kept in the price history. Tick "Show price history" to see past prices.

#### How do I fix a typing mistake in a price?
Use **Correct price**. It changes the price in place. If the price has really changed, use **Add / update price** instead, so the old one is kept.

#### How do I compare suppliers?
On an ingredient, open **Compare suppliers**. It ranks the prices in effect today, in one currency. Nothing is converted. You can include transport and enter a quantity to buy. Each row shows the price, transport, the share of the delivered price that is transport, availability, minimum order and quantity available. Rank 1 is marked Cheapest. Issues such as a missing price or an unavailable ingredient are shown on the row.

### 3.5 Specifications

#### What is a specification?
The nutrient requirements of a feed for one feeding stage. Nothing is built in. You enter the requirements from your own reference and record where they came from. Every specification needs a documented source, so add the data source first.

#### How do I create one?
Enter a name, a version, the feeding stage, optionally the breed or strain, the source and the publication year. Then add one row per nutrient with a **Minimum**, a **Maximum** and optionally a **Target**. Only minimum and maximum are checked. The target is shown for reference.

Things to know:
- A nutrient without a row has no requirement.
- Digestible and total values are different nutrients. A specification can use only one digestible basis, and amino acid bases are never mixed.
- A specification is Draft, Active or Archived. An archived specification is read-only. Set it back to Draft to edit it. Archived specifications are not offered when you choose a specification for a formulation or an optimiser run.
- A specification whose source is a user estimate is flagged as not being a published reference.

### 3.6 Importing and exporting ingredients
Open Import / export from the ingredients area. It needs the Nutritionist role.

- Download the **blank template**, then fill it in: one row per ingredient and data source.
- Leave a nutrient cell **blank** when the value is unknown. Blank is never read as zero.
- Existing ingredients are not changed. Only extra sourced values are added.
- **If any row has a problem, nothing is imported.** The result lists the problems so you can fix the file and try again.
- **Export** downloads ingredients with their sourced values, with an option to include inactive ingredients. Which value is used in calculations is not part of the file.

## 4. Pearson Square

### What does it do?
It blends **two** ingredients to reach **one** nutrient target, for example crude protein. It balances that single nutrient only and says nothing about the rest of the specification.

### How do I use it?
1. For each of Ingredient A and Ingredient B, choose **From my ingredients** or **Type a value**. A typed value is not tied to a stored source, and the result says so.
2. Choose the nutrient, enter the target and the batch size in kg.
3. Calculate.

### What do I get?
A square showing the two concentrations, the target in the middle and the parts on the other diagonal. Below it you get the kilograms and the percentage of the mix for each ingredient.

### When does it refuse?
The target must lie strictly between the two ingredient values. If it does not, the blend is impossible and the software explains why.

## 5. Manual formulation

### What does it do?
You choose ingredients and quantities, and the analysis updates as you type. It checks the mix against a specification and your own targets. It does not optimise.

### How do I use it?
1. Enter the batch size (kg).
2. Add ingredients and a quantity in kg for each. **Quantities must add up to the batch size.**
3. Optionally choose a nutritional specification. Its minimum and maximum limits are checked.
4. Optionally add your own targets (minimum and maximum for a nutrient). A target overrides the specification for the same nutrient.

### How do I read the result?
The overall status is one of:
- **Meets the targets set**: every limit was evaluated and satisfied. This does not mean the feed is nutritionally complete or safe.
- **Outside one or more targets**: at least one nutrient is below its minimum or above its maximum.
- **Cannot judge: missing data**: a limited nutrient has no value for one or more ingredients.
- **Quantities do not match the batch**.
- **No targets set**.

Each nutrient is marked Meets requirement, Below requirement, Above maximum or Missing nutritional data. Missing data is never treated as zero. The cost section shows the total, the cost per kg, per 50 kg bag and per 100 kg. If any ingredient has no price, the cost is not calculated and the ingredient is named.

### How do I save it?
Nutritionists can give it a name and Save. Saving keeps today's values and prices. Opening it again recalculates with the current ones. You can **Save changes** to an opened formulation or **Save as new**.

## 6. Optimiser (least-cost formulation)

### What does it do?
It finds the cheapest mix that meets the limits you give it, using linear programming. The calculation is deterministic: the same inputs give the same answer. Every run is recorded, and a successful one can be saved as a formulation. Running it needs the Nutritionist role. Viewers can still open earlier runs.

### How do I run it?
1. Enter the batch size (kg).
2. Choose a nutritional specification, add your own targets, or both. You need at least one of them. Your own targets override the specification for the same nutrient.
3. Choose the ingredients the optimiser may use. "Add all available ingredients" adds every ingredient that is not marked Unavailable.
4. For each ingredient you can set a minimum %, a maximum % and the kg available. A blank limit uses the ingredient's recorded default, shown beside the box. An ingredient with no recorded maximum is not capped.
5. Choose **Run optimiser**.

### What can the result be?
| Status shown | Meaning |
|---|---|
| Least-cost mix found | A mix meeting every limit was found. |
| No mix meets every limit | Infeasible. See the explanation below. |
| Problem is not bounded | The solver reported the problem as unbounded. Check the limits and the ingredient list. |
| Cannot solve: missing data | A price or a nutrient value is missing. Nothing was assumed. |
| The solver did not give a usable answer | The solver failed, or its answer failed the software's own re-check. It is never shown as a mix. |
| Could not round to whole grams | A mix exists in principle, but not as whole-gram quantities. |

### What does a successful result show?
- **Ingredients and cost**: quantity, percentage and cost of each ingredient used, and the total cost, cost per kg, per 50 kg bag and per 100 kg. Ingredients that were not needed are counted.
- **Nutrient margins**: how far each nutrient is above its minimum or below its maximum.
- **Binding**: a limit marked Binding is what stops the cost falling further. Relaxing it is the way to make the feed cheaper.
- **Ingredient limits reached**: ingredients held at their minimum inclusion, held at their maximum inclusion, or limited by the quantity available.

Quantities are made in whole grams and add up to the batch exactly. Limits may be tightened very slightly so that whole-gram quantities still meet them, and the cost can then be marginally higher. The result says when this happened.

### Why was a particular ingredient chosen?
The result shows the ingredient's price, nutrient values and the limits that bind. It does **not** prove why the solver preferred one ingredient over another. The software does not calculate shadow prices, so any explanation beyond the figures shown is not a proven cause.

### What if no mix exists?
The "Why no mix exists" section gives advice from an automatic check. It is advisory:
- If the minimum inclusions add up to more than the batch, or the ingredients cannot supply enough to fill the batch, it says so.
- It lists nutrient limits that cannot be reached with these ingredients, with the most or least they can give.
- It shows one set of limits that cannot all be met together. Other limits may also be involved. For each, it may give a value that would allow a mix if only that limit changed. "Changing this alone is not enough" means no change to that single limit helps.
- These values are exact limits. Whole-gram quantities may need a little more room than shown.

### What does missing data mean?
The result lists each ingredient that has no price or no value for a limited nutrient. Add the values or remove the ingredient, then run again.

### How do I save, download or reopen a run?
- **Save as formulation**: only an optimal run can be saved, and it needs a name. Saving is refused if prices, nutrient values or limits have changed since the run.
- **Download this run**: CSV or Excel. It is the recorded run as it was solved, whatever its result. A run is a record, not a formulation report. Save it as a formulation to get a report.
- **Recent runs** lists the latest runs with their status. Open any of them.
- If you change the inputs after a run, the screen warns that the result is out of date and asks you to run it again.

## 7. Compare formulations
Choose 2 to 6 saved formulations. Save an optimiser result as a formulation first if you want to compare it. Cost is compared only between formulations that meet their nutritional limits. A formulation that does not meet its limits keeps its costs but is not ranked, and the reason is given. The page compares cost, ingredients (% of batch) and nutrients, and the comparison can be downloaded.

## 8. Sensitivity ("what if?")

### What does it do?
It asks "what if?" of an earlier optimiser run. Each scenario changes that run's inputs and solves the problem again, then shows what happens to the cost and the mix. Nothing is saved.

### How do I use it?
1. Choose a **base run**. It must have produced a mix. If it did not, scenarios cannot be compared with it. You can also reach this page from a run with "Test what-if changes".
2. Build one or more scenarios from any of these changes:
   - **Price changes**: for example soybean meal up 20%. A negative number is a fall.
   - **Ingredients that become unavailable**.
   - **Ingredients to add**: can another ingredient make the feed cheaper?
   - **Transport**: a percentage change in transport cost. This needs transport to be included.
   - **Nutrient limits**: replaces both limits of a nutrient. A limit you leave blank is removed for this scenario.
3. Run the scenarios.

### How do I read it?
The base mix is shown first, then each scenario's cost, whether the mix changed, and how each ingredient's share moved. A scenario with no mix gives the reason. The analysis is solved again on the data stored now, so a downloaded file can differ from the screen if prices or values changed in between.

## 9. Reports and downloads

### How do I get a report?
Open **Reports** in the menu, choose a saved formulation, and press Download PDF, Download CSV or Download Excel. You can also open a **saved** formulation on the Formulation page, where the same downloads appear. The report is built from the saved version, so save your edits first.

### What does a report contain?
It restates the saved formulation and calculates nothing new. It includes quantities, inclusion percentages, prices, nutrient values, limits, the adequacy status, the total cost and cost per kg, the data source and verification status behind each value, and notes about anything that weakens the report. Examples are a draft or archived specification, values changed after saving, estimated or unverified data, or an incomplete cost. Every report ends with the safety notice. Missing values are shown as unknown or empty, never as zero.

Other downloads: an optimiser run (CSV, Excel), a comparison, and a sensitivity analysis.

## Ask FeedForm (help chat)

### What can I ask?
Questions about how to use the app. Open Ask FeedForm, type a question or tap a suggested one. Each answer lists the sections of the documentation it was given. It cannot see or change your data.

### Is the conversation saved?
No. It stays on the screen only and is cleared when you leave the page or choose Clear conversation. It may be switched off on your server.

## 10. Administrator pages

### Users
Administrators create people and set their display name and role. People who ask for an account on the sign-in page appear in **Account requests** at the top of the Users page. For each one the administrator chooses the role (it starts at Viewer) and presses Approve, or rejects the request. A rejected person can ask again. On a person's page they can deactivate the account (the person is signed out everywhere and cannot sign in until it is reactivated), reset the password to a new temporary password that the administrator passes on, see the person's sign-ins, and sign them out everywhere.

### Audit trail
A record of who did what and when. It records successful changes made by nutritionists and administrators.

## 11. Common problems

### "Choose a specification or add at least one target."
The optimiser needs at least one limit to work from. Pick a specification, add a target, or both.

### The optimiser says "Cannot solve: missing data".
An ingredient you selected has no price, or no value for a nutrient that has a limit. The result names each gap. Add the value or remove the ingredient.

### The optimiser says no mix meets every limit.
Read the "Why no mix exists" section. Common causes are minimum inclusions that add up to more than the batch, a nutrient limit these ingredients cannot reach, or a maximum inclusion or available quantity that is too low.

### I cannot run the optimiser or save anything.
Those actions need the Nutritionist role. Ask an administrator.

### The Pearson Square refuses my numbers.
The target must lie strictly between the two ingredient values.

### My manual formulation says the quantities do not match the batch.
The quantities must add up to the batch size.

### Saving an optimiser result is refused.
Prices, nutrient values or limits changed since the run. Run the optimiser again, then save.

### An import was rejected.
If any row has a problem, nothing is imported. Fix the rows the result lists, then try again.

### Why does a value show as Unverified or Estimated?
Its source type decides that. Supplier figures stay unverified until a laboratory confirms them. Your own estimates can only be marked Estimated.

## 12. Glossary

- **Batch size**: the total weight of one mix, in kg.
- **Inclusion (%)**: an ingredient's share of the batch.
- **Specification**: the nutrient requirements for a feeding stage, with a source.
- **Target**: your own minimum or maximum for a nutrient. It overrides the specification for that nutrient.
- **Binding limit**: a limit that stops the cost falling further.
- **Infeasible**: no mix meets every limit.
- **Verification status**: Verified, Unverified or Estimated, decided by the source type.
- **As fed**: nutrient values are entered as they are in the feed, not on a dry basis.

## 13. Safety statement

Feasible does not mean safe. Every output carries the same reminder: professional review is required before commercial feeding. Watch for data quality (values that are not laboratory-verified), aflatoxin-susceptible ingredients, limits on anti-nutritional factors, and premix rates, which must follow the manufacturer's instructions. This software supports a formulation decision. It does not replace the judgement of a qualified nutritionist.
