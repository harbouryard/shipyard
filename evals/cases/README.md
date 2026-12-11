# evals/cases/

- **Owner:** @harbouryard/product-owners
- **Purpose:** Eval cases, expected behaviour, golden answers and the scripts that build the synthetic test tenants.
- **Must never happen:** A case or golden answer changes in the same pull request as the code it judges, or real or production-derived customer data enters one.

The cases here, `reference/` included, belong to this project after the first
`copier copy`. `copier update` never adds, changes or deletes one, so a
template update cannot move a case together with the code it judges. When a
template release changes a reference case, its CHANGELOG migration notes say
what to change; make that change in a pull request of its own.
