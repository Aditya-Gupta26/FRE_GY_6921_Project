
import numpy as np
import pandas as pd

from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.linear_model import Ridge

from forecast_baseline import (
    build_dataset,
    expanding_forecasts,
    dm_test,
    CASH_ONLY,
    WITH_BASIS,
)

from config import TABLES


class RBFNetwork:
    """Gaussian radial basis function network."""

    def __init__(self, n_centers=10, sigma=1.0, alpha=0.1):
        self.n_centers = n_centers
        self.sigma = sigma
        self.alpha = alpha

        self.scaler = StandardScaler()
        self.centers = None
        self.model = Ridge(alpha=alpha)

    def _rbf_features(self, X):
        """Compute Gaussian activation values."""

        distances_sq = np.sum(
            (X[:, None, :] - self.centers[None, :, :]) ** 2,
            axis=2
        )

        return np.exp(
            -distances_sq / (2 * self.sigma ** 2)
        )

    def fit(self, X, y):
        """Train the RBF network."""

        X_scaled = self.scaler.fit_transform(X)

        kmeans = KMeans(
            n_clusters=self.n_centers,
            random_state=42,
            n_init=10
        )

        kmeans.fit(X_scaled)
        self.centers = kmeans.cluster_centers_

        Phi = self._rbf_features(X_scaled)

        self.model.fit(Phi, y)

        return self

    def predict(self, X):
        """Generate predictions."""

        X_scaled = self.scaler.transform(X)

        Phi = self._rbf_features(X_scaled)

        return self.model.predict(Phi)



@np.errstate(divide="ignore", over="ignore", invalid="ignore")
def expanding_rbf_forecasts(d, cols, rows,
                            n_centers=10,
                            sigma=1.0,
                            alpha=0.1):
    """Generate expanding-window RBF forecasts."""

    preds = []

    for i in rows:
        known = d[d["target_date"] <= d.at[i, "date"]]

        X_train = known[cols].to_numpy(dtype=float)
        y_train = known["y"].to_numpy(dtype=float)

        X_test = d.loc[[i], cols].to_numpy(dtype=float)

        model = RBFNetwork(
            n_centers=n_centers,
            sigma=sigma,
            alpha=alpha
        )

        model.fit(X_train, y_train)

        prediction = model.predict(X_test)[0]
        preds.append(prediction)

    return np.array(preds)




    
from itertools import product


def tune_rbf(d, cols, val):
    """Select RBF hyperparameters using validation MAE."""

    grid = list(product(
        [5, 10, 20],
        [0.5, 1.0, 2.0],
        [0.01, 0.1, 1.0]
    ))

    y_actual = 100 * d.loc[val, "y"].to_numpy()

    results = []

    for i, (k, sigma, alpha) in enumerate(grid, 1):

        preds = 100 * expanding_rbf_forecasts(
            d, cols, val,
            n_centers=k,
            sigma=sigma,
            alpha=alpha
        )

        errors = y_actual - preds

        mae = np.mean(np.abs(errors))
        rmse = np.sqrt(np.mean(errors ** 2))

        results.append({
            "n_centers": k,
            "sigma": sigma,
            "alpha": alpha,
            "MAE": mae,
            "RMSE": rmse
        })

        print(
            f"[{i}/{len(grid)}] "
            f"K={k}, sigma={sigma}, alpha={alpha}, "
            f"MAE={mae:.4f}",
            flush=True
        )

    results = pd.DataFrame(results)
    results = results.sort_values("MAE")

    return results


if __name__ == "__main__":

    d = build_dataset()

    val = d.index[
        d["period"] == "validation"
    ].to_numpy()

    print("\nTuning RBF without basis...\n")

    cash_results = tune_rbf(d, CASH_ONLY, val)

    print("\nTuning RBF with basis...\n")

    basis_results = tune_rbf(d, WITH_BASIS, val)

    print("\nTop 5 configurations without basis:")
    print(cash_results.head().to_string(index=False))

    print("\nTop 5 configurations with basis:")
    print(basis_results.head().to_string(index=False))

    cash_results.to_csv(
        TABLES / "rbf_tuning_cash_only.csv",
        index=False
    )

    basis_results.to_csv(
        TABLES / "rbf_tuning_with_basis.csv",
        index=False
    )

    print("\nHyperparameter optimization complete.")
    
    
    # Final out-of-sample evaluation

    test = d.index[
        d["period"] == "test"
    ].to_numpy()

    y_actual = 100 * d.loc[test, "y"].to_numpy()

    print("\nRunning final out-of-sample evaluation...")

    predictions = {
        "Persistence": np.zeros(len(test)),

        "Linear regression without basis":
            100 * expanding_forecasts(
                d, CASH_ONLY, test
            ),

        "Linear regression with basis":
            100 * expanding_forecasts(
                d, WITH_BASIS, test
            ),

        "RBF without basis":
            100 * expanding_rbf_forecasts(
                d, CASH_ONLY, test,
                n_centers=int(cash_results.iloc[0]["n_centers"]),
                sigma=cash_results.iloc[0]["sigma"],
                alpha=cash_results.iloc[0]["alpha"]
            ),

        "RBF with basis":
            100 * expanding_rbf_forecasts(
                d, WITH_BASIS, test,
                n_centers=int(basis_results.iloc[0]["n_centers"]),
                sigma=basis_results.iloc[0]["sigma"],
                alpha=basis_results.iloc[0]["alpha"]
            )
    }

    results = []

    for name, preds in predictions.items():

        errors = y_actual - preds

        mae = np.mean(np.abs(errors))
        rmse = np.sqrt(np.mean(errors ** 2))

        moved = y_actual != 0

        if name == "Persistence":
            da = np.nan
            dm_stat = np.nan
            dm_p = np.nan
        else:
            da = 100 * np.mean(
                np.sign(preds[moved]) ==
                np.sign(y_actual[moved])
            )

            dm_stat, dm_p = dm_test(
                errors, y_actual
            )

        results.append({
            "Model": name,
            "Weeks": len(test),
            "MAE": mae,
            "RMSE": rmse,
            "Directional_accuracy_pct": da,
            "DM_statistic": dm_stat,
            "DM_p_value": dm_p
        })

    test_results = pd.DataFrame(results)

    print("\nFinal test results (2022-2025):")
    print(test_results.round(4).to_string(index=False))

    test_results.to_csv(
        TABLES / "table6_forecast_test.csv",
        index=False
    )

    basis_tests = []

    for family in ["Linear regression", "RBF"]:

        errors_without = y_actual - predictions[f"{family} without basis"]
        errors_with = y_actual - predictions[f"{family} with basis"]

        dm_stat, dm_p = dm_test(errors_with, errors_without)

        basis_tests.append({
            "Model": family,
            "Weeks": len(test),
            "MAE_without_basis": np.mean(np.abs(errors_without)),
            "MAE_with_basis": np.mean(np.abs(errors_with)),
            "DM_statistic": dm_stat,
            "DM_p_value": dm_p
        })

    basis_test = pd.DataFrame(basis_tests)

    print("\nWith basis against the same model without basis (2022-2025):")
    print(basis_test.round(4).to_string(index=False))

    basis_test.to_csv(
        TABLES / "forecast_basis_test.csv",
        index=False
    )

    forecast_data = d.loc[
        test, ["date", "target_date", "cash", "basis"]
    ].copy()

    forecast_data["Actual_change_cents"] = y_actual

    for name, preds in predictions.items():
        forecast_data[name] = preds

    forecast_data.to_csv(
        TABLES / "forecast_test_predictions.csv",
        index=False
    )

    print("\nFinal evaluation complete.")

