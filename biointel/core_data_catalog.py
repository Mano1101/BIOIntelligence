"""Curated data-source registry for BIOINTELLIGENCE research workflows.

The registry records authoritative access routes and licence notes. It does
not imply that all resources are downloaded or licensed for redistribution.
"""
DATA_SOURCES = [
    {"name":"Reactome","domain":"pathways,reactions,entities","access":"REST + bulk",
     "url":"https://reactome.org/download-data","api":"https://reactome.org/dev/content-service/",
     "licence":"CC BY 4.0; retain attribution and verify release-specific terms",
     "local_pack":"recommended","priority":"critical"},
    {"name":"WikiPathways","domain":"pathways","access":"REST + GMT",
     "url":"https://www.wikipathways.org/","api":"https://www.wikipathways.org/","licence":"Per dataset; check pathway/source attribution",
     "local_pack":"recommended","priority":"high"},
    {"name":"Gene Ontology","domain":"functional annotations","access":"GAF/GO OBO",
     "url":"https://geneontology.org/docs/download-ontology/","api":"https://geneontology.org/docs/download-annotations/",
     "licence":"Check GO data-use and attribution terms","local_pack":"recommended","priority":"high"},
    {"name":"NCBI Gene","domain":"gene identifiers and aliases","access":"gene_info bulk",
     "url":"https://ftp.ncbi.nlm.nih.gov/gene/DATA/","api":"https://www.ncbi.nlm.nih.gov/datasets/docs/v2/api/",
     "licence":"US government work; source attribution recommended","local_pack":"recommended","priority":"critical"},
    {"name":"STRING","domain":"functional associations","access":"REST + bulk",
     "url":"https://string-db.org/","api":"https://string-db.org/help/api/",
     "licence":"STRING terms; check redistribution and attribution requirements",
     "local_pack":"optional","priority":"critical"},
    {"name":"Rhea","domain":"curated biochemical reactions","access":"REST + RDF/SPARQL",
     "url":"https://www.rhea-db.org/","api":"https://www.rhea-db.org/help/rest-api",
     "licence":"Check Rhea data licence and attribution","local_pack":"optional","priority":"critical"},
    {"name":"PubChem","domain":"chemical identity, bioassays","access":"PUG REST + bulk",
     "url":"https://pubchem.ncbi.nlm.nih.gov/","api":"https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest",
     "licence":"PubChem records may include third-party content; retain source-level attribution",
     "local_pack":"optional","priority":"critical"},
    {"name":"ChEBI","domain":"chemical entities and ontology","access":"REST + downloads",
     "url":"https://www.ebi.ac.uk/chebi/","api":"https://www.ebi.ac.uk/chebi/webServices.do",
     "licence":"Check release licence","local_pack":"optional","priority":"high"},
    {"name":"ChEMBL","domain":"bioactivity and drug-like compounds","access":"REST + downloads",
     "url":"https://www.ebi.ac.uk/chembl/","api":"https://chembl.gitbook.io/chembl-interface-documentation/web-services",
     "licence":"Check current ChEMBL licence","local_pack":"optional","priority":"high"},
    {"name":"UniProt","domain":"protein sequences and annotations","access":"REST + bulk",
     "url":"https://www.uniprot.org/","api":"https://www.uniprot.org/api-documentation",
     "licence":"CC BY 4.0 for UniProt data; cite release","local_pack":"optional","priority":"critical"},
    {"name":"RCSB PDB","domain":"experimental macromolecular structures","access":"REST + bulk",
     "url":"https://www.rcsb.org/","api":"https://data.rcsb.org/","licence":"Per-entry wwPDB terms; retain citations",
     "local_pack":"optional","priority":"high"},
    {"name":"GEO","domain":"gene expression and perturbation datasets","access":"FTP/API",
     "url":"https://www.ncbi.nlm.nih.gov/geo/","api":"https://www.ncbi.nlm.nih.gov/geo/info/geo_paccess.html",
     "licence":"Per-study terms; check human-subject restrictions","local_pack":"optional","priority":"high"},
    {"name":"PRIDE","domain":"proteomics raw and processed data","access":"PRIDE API + FTP",
     "url":"https://www.ebi.ac.uk/pride/","api":"https://www.ebi.ac.uk/pride/ws/archive/v2/","licence":"Per-study terms",
     "local_pack":"optional","priority":"medium"},
    {"name":"DepMap","domain":"cancer cell-line dependency and omics","access":"download portal",
     "url":"https://depmap.org/portal/","api":"https://depmap.org/portal/download/","licence":"Per-release terms",
     "local_pack":"optional","priority":"high"},
    {"name":"LINCS / Connectivity Map","domain":"perturbation signatures","access":"API + downloads",
     "url":"https://lincsproject.org/","api":"https://clue.io/","licence":"Per-resource terms",
     "local_pack":"optional","priority":"high"},
    {"name":"Cellosaurus","domain":"cell-line identity and authentication metadata","access":"REST + downloads",
     "url":"https://www.cellosaurus.org/","api":"https://api.cellosaurus.org/","licence":"Check current Cellosaurus terms",
     "local_pack":"recommended","priority":"high"},
    {"name":"Open Targets","domain":"target-disease evidence","access":"GraphQL + downloads",
     "url":"https://platform.opentargets.org/","api":"https://platform-docs.opentargets.org/","licence":"Per data-source terms",
     "local_pack":"optional","priority":"medium"},
]


def get_catalog():
    return [dict(x) for x in DATA_SOURCES]


def by_priority():
    order = {"critical":0, "high":1, "medium":2, "low":3}
    return sorted(get_catalog(), key=lambda x: order.get(x["priority"], 9))
