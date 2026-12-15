"""Single-cell and spatial transcriptomics exploratory analysis.

Input convention: genes are rows and cells/spots are columns, with a gene identifier
column. Outputs are descriptive QC/embedding/marker summaries, not a replacement
for a validated Scanpy/Seurat workflow.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from .lazy_import import lazy_attr, lazy_module

# Loaded on first use: see lazy_import for why.
stats = lazy_module("scipy.stats")
multipletests = lazy_attr("statsmodels.stats.multitest", "multipletests")
PCA = lazy_attr("sklearn.decomposition", "PCA")
KMeans = lazy_attr("sklearn.cluster", "KMeans")


def counts_from_frame(df: pd.DataFrame, gene_col: str) -> tuple[list[str], list[str], np.ndarray]:
    if gene_col not in df.columns:
        raise ValueError(f"Gene identifier column '{gene_col}' not found.")
    sample_cols = [c for c in df.columns if c != gene_col]
    if not sample_cols:
        raise ValueError("No cell/spot count columns found.")
    genes = df[gene_col].astype(str).tolist()
    if any(not g.strip() for g in genes):
        raise ValueError("Gene identifiers cannot be blank.")
    if pd.Series(genes).duplicated().any():
        raise ValueError("Gene identifiers must be unique; aggregate duplicate genes first.")
    mat = df[sample_cols].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(mat).all():
        raise ValueError("Count matrix contains missing or non-finite values.")
    if (mat < 0).any():
        raise ValueError("Counts cannot be negative.")
    if not np.allclose(mat, np.round(mat), atol=1e-6):
        raise ValueError("Raw count input must contain integer counts, not normalized expression.")
    return genes, [str(c) for c in sample_cols], np.round(mat).astype(np.int64)


def qc_metrics(genes: list[str], cells: list[str], counts: np.ndarray,
               mito_prefixes: tuple[str, ...] = ("MT-", "mt-")) -> pd.DataFrame:
    x = np.asarray(counts, dtype=float)
    if x.ndim != 2 or x.shape != (len(genes), len(cells)):
        raise ValueError("Matrix shape must be genes × cells.")
    if not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("Counts must be finite and non-negative.")
    total = x.sum(axis=0)
    detected = (x > 0).sum(axis=0)
    mito = np.array([g.startswith(mito_prefixes) for g in genes], dtype=bool)
    mito_counts = x[mito].sum(axis=0) if mito.any() else np.zeros(x.shape[1])
    pct = np.divide(100*mito_counts, total, out=np.zeros_like(total), where=total>0)
    return pd.DataFrame({"cell": cells, "total_counts": total.astype(int),
                         "detected_genes": detected.astype(int),
                         "mitochondrial_counts": mito_counts.astype(int),
                         "mitochondrial_percent": pct})


def filter_cells(counts: np.ndarray, metrics: pd.DataFrame, min_genes: int = 200,
                 max_mito_percent: float = 20.0, min_counts: int = 500) -> tuple[np.ndarray, np.ndarray]:
    if min_genes < 0 or min_counts < 0 or not 0 <= max_mito_percent <= 100:
        raise ValueError("Invalid QC thresholds.")
    keep = ((metrics.detected_genes.to_numpy() >= min_genes) &
            (metrics.total_counts.to_numpy() >= min_counts) &
            (metrics.mitochondrial_percent.to_numpy() <= max_mito_percent))
    return np.asarray(counts)[:, keep], keep


def normalize_log1p(counts: np.ndarray, target_sum: float = 10000.0) -> np.ndarray:
    x = np.asarray(counts, dtype=float)
    if x.ndim != 2 or not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("Counts must be a finite, non-negative genes × cells matrix.")
    if target_sum <= 0:
        raise ValueError("Target library size must be positive.")
    totals = x.sum(axis=0)
    scaled = np.divide(x * target_sum, totals, out=np.zeros_like(x), where=totals > 0)
    return np.log1p(scaled)


def highly_variable_genes(log_expr: np.ndarray, n_top: int = 2000) -> tuple[np.ndarray, pd.DataFrame]:
    x = np.asarray(log_expr, dtype=float)
    if x.ndim != 2 or not np.isfinite(x).all():
        raise ValueError("Expression matrix must be finite and two-dimensional.")
    if n_top < 2:
        raise ValueError("Select at least two highly variable genes.")
    means = x.mean(axis=1)
    variances = x.var(axis=1, ddof=1) if x.shape[1] > 1 else np.zeros(x.shape[0])
    dispersion = np.divide(variances, means, out=np.zeros_like(variances), where=means > 0)
    order = np.argsort(variances)[::-1][:min(n_top, x.shape[0])]
    mask = np.zeros(x.shape[0], dtype=bool)
    mask[order] = True
    return mask, pd.DataFrame({"mean": means, "variance": variances,
                               "dispersion": dispersion, "highly_variable": mask})


def pca_embedding(log_expr: np.ndarray, n_components: int = 20) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(log_expr, dtype=float)
    if x.ndim != 2 or x.shape[1] < 2 or x.shape[0] < 2:
        raise ValueError("PCA requires at least two genes and two cells.")
    if not np.isfinite(x).all():
        raise ValueError("Expression matrix contains non-finite values.")
    n = min(int(n_components), x.shape[0], x.shape[1]-1)
    if n < 1:
        raise ValueError("Not enough samples for PCA.")
    model = PCA(n_components=n, svd_solver="full")
    scores = model.fit_transform(x.T)
    return scores, model.explained_variance_ratio_


def cluster_cells(embedding: np.ndarray, n_clusters: int = 5, random_state: int = 0) -> np.ndarray:
    x = np.asarray(embedding, dtype=float)
    if x.ndim != 2 or x.shape[0] < 2 or not np.isfinite(x).all():
        raise ValueError("Clustering requires a finite cell embedding with at least two cells.")
    if not 2 <= n_clusters <= x.shape[0]:
        raise ValueError("Number of clusters must be between 2 and the number of cells.")
    return KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10).fit_predict(x)


def marker_tests(log_expr: np.ndarray, genes: list[str], labels: np.ndarray) -> pd.DataFrame:
    x = np.asarray(log_expr, dtype=float)
    labels = np.asarray(labels)
    if x.shape != (len(genes), len(labels)):
        raise ValueError("Expression matrix must be genes × cells and match labels.")
    rows = []
    for cluster in sorted(np.unique(labels).tolist()):
        in_group = labels == cluster
        if in_group.sum() < 2 or (~in_group).sum() < 2:
            continue
        a, b = x[:, in_group], x[:, ~in_group]
        pvals = np.array([stats.ttest_ind(a[i], b[i], equal_var=False).pvalue
                          for i in range(x.shape[0])])
        pvals = np.nan_to_num(pvals, nan=1.0, posinf=1.0, neginf=1.0)
        qvals = multipletests(pvals, method="fdr_bh")[1]
        for i, gene in enumerate(genes):
            rows.append({"cluster": int(cluster), "gene": gene,
                         "mean_in": float(a[i].mean()), "mean_out": float(b[i].mean()),
                         "log2fc": float((a[i].mean()-b[i].mean())/np.log(2)),
                         "p": float(pvals[i]), "q_fdr_bh": float(qvals[i])})
    return pd.DataFrame(rows).sort_values(["cluster", "q_fdr_bh", "log2fc"],
                                          ascending=[True, True, False]).reset_index(drop=True) if rows else pd.DataFrame(
        columns=["cluster","gene","mean_in","mean_out","log2fc","p","q_fdr_bh"])


def validate_spatial_coordinates(coords: pd.DataFrame, spot_col: str = "spot",
                                 x_col: str = "x", y_col: str = "y") -> pd.DataFrame:
    for col in (spot_col, x_col, y_col):
        if col not in coords.columns:
            raise ValueError(f"Spatial coordinate table is missing '{col}'.")
    out = coords[[spot_col, x_col, y_col]].copy()
    out[spot_col] = out[spot_col].astype(str)
    out[x_col] = pd.to_numeric(out[x_col], errors="coerce")
    out[y_col] = pd.to_numeric(out[y_col], errors="coerce")
    if out[spot_col].duplicated().any():
        raise ValueError("Spot identifiers must be unique.")
    if out[[x_col, y_col]].isna().any().any() or not np.isfinite(out[[x_col,y_col]].to_numpy()).all():
        raise ValueError("Spatial coordinates must be finite numeric values.")
    return out


def spatial_expression_summary(genes: list[str], spots: list[str], counts: np.ndarray,
                               coords: pd.DataFrame, gene_name: str,
                               spot_col: str = "spot", x_col: str = "x", y_col: str = "y") -> pd.DataFrame:
    if gene_name not in genes:
        raise ValueError(f"Gene '{gene_name}' is not present in the expression matrix.")
    c = validate_spatial_coordinates(coords, spot_col, x_col, y_col)
    if set(spots) != set(c[spot_col]):
        raise ValueError("Coordinate spot IDs must match count-matrix spot columns exactly.")
    pos = {s:i for i,s in enumerate(spots)}
    vals = np.asarray(counts, dtype=float)[genes.index(gene_name)]
    c["expression_count"] = [float(vals[pos[s]]) for s in c[spot_col]]
    return c



def backed_h5ad_qc(path: str, output_csv: str | None = None, chunk_size: int = 2048,
                   mito_prefixes: tuple[str, ...] = ("MT-", "mt-")) -> pd.DataFrame:
    """Calculate per-cell QC from an H5AD in backed mode without densifying all X.

    Iterates over observation blocks. Sparse blocks are handled sparsely; dense
    blocks are converted only one block at a time. This is a QC pass, not a
    full in-memory clustering/DE workflow.
    """
    try:
        import anndata as ad
    except ImportError as exc:
        raise ImportError('Backed H5AD QC requires anndata. Install anndata to use this workflow.') from exc
    if chunk_size < 1: raise ValueError('chunk_size must be at least 1.')
    adata=ad.read_h5ad(path, backed='r')
    try:
        n_obs,n_vars=int(adata.n_obs),int(adata.n_vars)
        if not n_obs or not n_vars: raise ValueError('H5AD expression matrix is empty.')
        var_names=[str(x) for x in adata.var_names]
        mito=np.array([g.startswith(mito_prefixes) for g in var_names],dtype=bool)
        rows=[]
        for start in range(0,n_obs,chunk_size):
            stop=min(n_obs,start+chunk_size)
            block=adata.X[start:stop, :]
            try:
                import scipy.sparse as sp
                if sp.issparse(block):
                    totals=np.asarray(block.sum(axis=1)).ravel()
                    detected=np.asarray((block>0).sum(axis=1)).ravel()
                    mito_counts=np.asarray(block[:,mito].sum(axis=1)).ravel() if mito.any() else np.zeros(stop-start)
                else:
                    arr=np.asarray(block)
                    totals=arr.sum(axis=1); detected=(arr>0).sum(axis=1)
                    mito_counts=arr[:,mito].sum(axis=1) if mito.any() else np.zeros(stop-start)
            except Exception as exc:
                raise RuntimeError(f'Could not read H5AD observation block {start}:{stop}: {exc}') from exc
            pct=np.divide(100*mito_counts,totals,out=np.zeros_like(totals,dtype=float),where=totals>0)
            obs_block = adata.obs.iloc[start:stop]
            for j, i in enumerate(range(start, stop)):
                row = {'cell': str(adata.obs_names[i]), 'total_counts': int(totals[j]),
                       'detected_genes': int(detected[j]), 'mitochondrial_counts': int(mito_counts[j]),
                       'mitochondrial_percent': float(pct[j])}
                # Preserve cell-level experimental annotations in the QC export.
                for col, value in obs_block.iloc[j].items():
                    row[f'obs_{col}'] = value if np.isscalar(value) else str(value)
                rows.append(row)
        result=pd.DataFrame(rows)
        result.attrs.update({'n_obs':n_obs,'n_vars':n_vars,'chunk_size':chunk_size,'backed':True})
        if output_csv: result.to_csv(output_csv,index=False)
        return result
    finally:
        adata.file.close()


def backed_h5ad_embedding(path: str, output_dir: str, n_top_genes: int = 2000,
                          chunk_size: int = 1024, n_pcs: int = 30,
                          n_neighbors: int = 15, resolution: float = 0.8,
                          annotation_csv: str | None = None) -> dict:
    """Backed H5AD workflow: streaming gene variance, then HVG-only embedding.

    The full expression matrix is not densified. Only the selected HVG matrix is
    materialized for PCA/UMAP/clustering. Requires anndata, scanpy and leidenalg.
    """
    from pathlib import Path
    try:
        import anndata as ad
        import scanpy as sc
        import scipy.sparse as sp
    except ImportError as exc:
        raise ImportError('Backed embedding requires anndata, scanpy, scipy and leidenalg. Install these in the BIOINTELLIGENCE environment.') from exc
    if chunk_size < 1 or n_top_genes < 2 or n_pcs < 2 or n_neighbors < 2:
        raise ValueError('Chunk size, HVG count, PCs and neighbors must be valid positive values.')
    out = Path(output_dir).expanduser().resolve(); out.mkdir(parents=True, exist_ok=True)
    source = ad.read_h5ad(path, backed='r')
    try:
        n_obs, n_vars = source.shape
        if n_obs < 4 or n_vars < 3: raise ValueError('At least 4 cells and 3 genes are required.')
        sums = np.zeros(n_vars, dtype=np.float64); sums2 = np.zeros(n_vars, dtype=np.float64)
        n = 0
        for start in range(0, n_obs, chunk_size):
            block = source.X[start:min(n_obs, start+chunk_size), :]
            if sp.issparse(block):
                sums += np.asarray(block.sum(axis=0)).ravel()
                sums2 += np.asarray(block.power(2).sum(axis=0)).ravel()
            else:
                arr = np.asarray(block, dtype=np.float64)
                sums += arr.sum(axis=0); sums2 += np.square(arr).sum(axis=0)
            n += block.shape[0]
        means = sums / n
        variances = np.maximum(0, (sums2 - (sums*sums/n)) / max(1, n-1))
        top = np.sort(np.argsort(variances)[::-1][:min(n_top_genes, n_vars)])
        # Read selected columns in observation chunks only.
        blocks=[]
        for start in range(0, n_obs, chunk_size):
            block=source.X[start:min(n_obs,start+chunk_size), top]
            blocks.append(block.tocsr() if sp.issparse(block) else np.asarray(block))
        X = sp.vstack(blocks, format='csr') if any(sp.issparse(b) for b in blocks) else np.vstack(blocks)
        obs = source.obs.copy(); var = source.var.iloc[top].copy()
        adata = ad.AnnData(X=X, obs=obs, var=var)
        adata.var['streaming_variance'] = variances[top]
        sc.pp.normalize_total(adata, target_sum=1e4)
        sc.pp.log1p(adata)
        sc.pp.scale(adata, max_value=10)
        sc.tl.pca(adata, n_comps=min(n_pcs, adata.n_vars-1, adata.n_obs-1), svd_solver='arpack')
        sc.pp.neighbors(adata, n_neighbors=min(n_neighbors, n_obs-1), n_pcs=adata.obsm['X_pca'].shape[1])
        sc.tl.umap(adata)
        sc.tl.leiden(adata, resolution=float(resolution), key_added='biointel_cluster')
        if annotation_csv:
            mapping = pd.read_csv(annotation_csv)
            if not {'cluster','cell_type'}.issubset(mapping.columns):
                raise ValueError('Annotation CSV must contain cluster and cell_type columns.')
            if mapping.cluster.astype(str).duplicated().any(): raise ValueError('Each cluster must have one annotation row.')
            lookup = dict(zip(mapping.cluster.astype(str), mapping.cell_type.astype(str)))
            adata.obs['biointel_cell_type'] = adata.obs['biointel_cluster'].astype(str).map(lookup).fillna('Unassigned')
        obs_out = adata.obs.copy()
        obs_out['UMAP1'] = adata.obsm['X_umap'][:,0]; obs_out['UMAP2'] = adata.obsm['X_umap'][:,1]
        obs_out.to_csv(out/'cell_embeddings_annotations.csv', index=True)
        pd.DataFrame({'gene':adata.var_names.astype(str), 'streaming_variance':variances[top]}).to_csv(out/'selected_hvg.csv', index=False)
        adata.write_h5ad(out/'hvg_embedding.h5ad')
        return {'cells':int(n_obs),'genes_total':int(n_vars),'hvg':int(len(top)),
                'clusters':int(adata.obs.biointel_cluster.nunique()),'output_dir':str(out),
                'embedding_csv':str(out/'cell_embeddings_annotations.csv'),
                'h5ad':str(out/'hvg_embedding.h5ad')}
    finally:
        source.file.close()
