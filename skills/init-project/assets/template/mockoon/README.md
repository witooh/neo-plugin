# Mockoon: external dependency stubs

This is the **repo instance** of the e2e stub setup described generically in
`.kiro/steering/e2e.md`. Every external HTTP upstream the service calls in
the compose stack (local and CI) is stubbed by
[Mockoon](https://mockoon.com/): each upstream is its **own environment file on its own
port**, one Mockoon process serving them all.

The compose service is already wired (`mockoon/cli:9.7.0`, port `8500`). There are
**no upstreams yet**, so `placeholder.json` is an empty environment that lets the
container start. neo replaces it when the first integration lands:

1. Create `<name>.json` (unique env `uuid`; port `8500` for the first stub, then `8501`, …).
2. In `docker-compose.yaml` `mockoon.command`, the first stub **replaces** `/data/placeholder.json` and keeps
   port `8500`; delete `placeholder.json`. Append each later file to both `--data` and `--port`, in the same
   order, and expose its port. Two files on one port stop the container. Keep the image tag
   (`.kiro/steering/tooling.md`, Standard images).
3. Point the adapter's `base_url` in `config/config.yaml` at it (e.g. `http://mockoon:8500`).

The general stub conventions are in `.kiro/steering/e2e.md`. What is special about Mockoon (checked on 9.7.0):

- **Route order:** the first match in the file's `rootChildren` wins, so list an exact path before one with a
  parameter. Give every route an entry `{"type": "route", "uuid": "<route uuid>"}` there, or in the `children` of
  its folder: a missing route is still served, but after all the listed ones.
- **Several responses:** the first response whose rules match answers. When none matches, the one marked
  `default` answers.
- **Body:** it is stored as one escaped JSON string, so edit it in the Mockoon app, not by hand.
- **Templating** (`{{faker …}}`, `{{body …}}`, `{{queryParam …}}`) works only in a response with
  `disableTemplating: false`.
- **After an edit:** run `docker compose restart mockoon`. Mockoon reads the files only when it starts, and
  `make compose-up` does not recreate the container when only a stub file changed.
