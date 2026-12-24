# BIOINTELLIGENCE 0.26.0

## Biological Model Knowledge Integration

- Added Reactome Analysis Service client for gene/protein identifier over-representation.
- Added Reactome species/taxonomy selection, disease-pathway inclusion setting and pathway statistics table.
- Added Reactome Content Service pathway record retrieval with disease flag and disease names/identifiers.
- Added Reactome Pathway Browser links, CSV export and project-history provenance.
- Added API response parsing tests and documentation.
- Preserved existing STRING enrichment, interaction network and user-curated mechanism edge workflows.

## Limitations

Reactome pathway enrichment is not pathway activation or causal evidence. The app does not
automatically convert Reactome pathway membership into directional activation/inhibition
edges or calibrated ODE reactions. Online availability and database release affect results.
