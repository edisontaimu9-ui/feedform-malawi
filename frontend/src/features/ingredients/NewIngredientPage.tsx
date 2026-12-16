import { Link, useNavigate } from "react-router-dom";
import { ingredientApi, referenceApi } from "../../api/endpoints";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import { IngredientForm } from "./IngredientForm";

export function NewIngredientPage() {
  const navigate = useNavigate();
  const categories = useApi(referenceApi.categories);
  return (
    <>
      <p>
        <Link to="/ingredients">← Ingredients</Link>
      </p>
      <h1>New ingredient</h1>
      <p className="muted">Add the ingredient first, then record its nutrient values with their sources.</p>
      <FormError error={categories.error} />
      <section className="card">
        <IngredientForm
          categories={categories.data ?? []}
          submitLabel="Create ingredient"
          onSubmit={async (data) => {
            const created = await ingredientApi.create(data);
            navigate(`/ingredients/${created.id}`);
          }}
        />
      </section>
    </>
  );
}
