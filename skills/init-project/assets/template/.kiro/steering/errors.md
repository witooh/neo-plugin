---
inclusion: always
---

# Errors

The one guide for errors in every layer. The standard belongs to common-lib (`stderr` and `stdresp`, v2.3.0 or
newer): its README, "Error codes", has the format and the API.

## What a caller sees

- An error answers exactly `responseCode`, `errorCode` and `errorMessage`. The status follows `responseCode`, and
  no code in this repo sets one.
- `errorMessage` is for logs and support, never text for a customer. Upstream, driver or panic text never goes
  into it: that is the cause, which is only logged.

## Which code

| `responseCode` | Use it when | Status | Code |
|---|---|---|---|
| `001` | the request is wrong | 400 | reserved: `<PREFIX>-1001` for a missing or empty value, `<PREFIX>-1002` for a wrong format, range, length or enum |
| `002` | a business rule says no | 400 | `2xxx`–`7xxx`, grouped by domain |
| `003` | what was asked for does not exist | 404 | `2xxx`–`7xxx` |
| `004` | a duplicate or a conflict | 409 | `2xxx`–`7xxx` |
| `005` | a dependency did not process the call, so repeating it is safe | 503 | `8xxx`, one per dependency |
| `006` | a dependency may have processed the call: check before repeating it | 504 | `8xxx`, another one per dependency |
| `999` | anything without a code, so a defect | 500 | reserved: `<PREFIX>-9001` |

- `<PREFIX>` has 2 or 3 letters and belongs to one service. Ask before you pick a new one.
- A failure reason that is stored in a table is not an error code. Keep the two apart.

## The catalog

`internal/core/domain/errorcatalog/errors.json` has one row per code that this service declares. The service does
not start with an invalid catalog.

- A code is a row, a `Ref`, one constructor and an entry in `ErrorRefs()`, always all four. Delete a
  constructor that nobody calls.
- `message` has at most 255 bytes. A Thai character is 3 bytes.
- `condition` says when the error happens. Always fill it in.
- `raisedBy` names who returns the code, joined by `", "`: the usecase's package name in Title Case
  (`cancel_order` → `Cancel Order`), or a Title Case name for a source that is no usecase (`Order Event Consumer`).
  `All` stands alone, and only on an `8xxx` code that every usecase raises.

## Who does what

- **Domain** declares the codes and the only constructors. A business error has no cause. A validation error names
  its field: `NewMandatoryFieldMissingError(field, detail)` or `NewInvalidFieldFormatError(field, detail)`.
- **A port** declares its failures as plain sentinels or typed errors, without a code. The usecase decides what
  they mean.
- **Repository** wraps a driver failure with `NewDBError`, the only coded error that an adapter returns.
- **Gateway, cache and event bus** return the port's failure or the plain error, never a code (`integration.md`).
- **Usecase** picks the code where the decision is made. It maps every port failure to a domain constructor with
  the cause, and passes an error that already has a code through. It never returns a plain error, and it adds
  its name to `raisedBy`.
- **A side effect that may fail** without changing the outcome, such as publishing after the commit, is logged
  at `warn` and not returned.
- **Handler** calls `c.Error(err)` and returns. It never chooses a status or writes an error body. A bind failure
  goes through `shared.HandleValidationError`.
- **Consumer** has no body to answer, but uses the same codes in its log.
- **Exception:** an inbound partner contract with its own error body is rendered as that contract says. Record it
  in `repo-instance.md`.

Never use the old API (`GinErrorHandler`, `stderr.NewBusinessRuleError` and the other typed constructors): the
caller gets `9001`.

## Adding or changing an error

1. Pick the class and the range from the table.
2. Add the four parts of the catalog, and raise it in the usecase. A new usecase that raises an existing code
   also goes into `raisedBy`.
3. Test the constructor's code, each rejection of the usecase (`stderr.HasCode`), and the whole body in a handler
   or e2e test.
4. Update the endpoint's `### Error Responses` in `bruno/` and the Appendix-E table in `README.md`.
