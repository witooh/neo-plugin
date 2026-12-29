---
inclusion: fileMatch
fileMatchPattern: "**/bruno/**"
---

# API Request Collection (Bruno)

- **The code is the source of truth.** Create, refresh and check the collection with the `bruno` skill, which owns
  the file layout and the format of the tables. Never edit a contract by hand to say what the code does not do.
- The `docs:` block of a request is the contract of its endpoint. A new or changed endpoint, or a changed error, updates
  it in the same merge request.
- One request per endpoint, in kebab-case, in a folder named after the `<resource>`.
- `docs:` is read by the teams that call the API: no ticket or AC number, no path in this repo, no working note.
- Every value that can change is a variable of the environment. Only `local.yml` gives an id a value, the same one
  that the stubs and the seed data use. No secret in any of them.
- The common error body is described once, in `opencollection.yml`. A request lists only its own errors.
