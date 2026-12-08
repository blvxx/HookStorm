# HookStorm Licensing and Rights Map

**Status:** Repository-level working policy; not legal advice.  
**Last reviewed:** 7 December 2026  
**Repository:** [blvxx/HookStorm](https://github.com/blvxx/HookStorm)

> This document records what the repository currently says and the checks required before changing licensing. It does not establish legal ownership, replace an agreement, or grant rights beyond the license files already published.

## 1. Current licensing position

The public HookStorm repository currently declares the **MIT License**:

- the root `LICENSE` file contains the MIT license text;
- `pyproject.toml` declares `license = "MIT"`;
- `README.md` displays an MIT license badge;
- `CONTRIBUTING.md` says contributions are provided under the project's MIT license.

The current copyright notice in `LICENSE` is:

```text
Copyright (c) 2026 HookStorm Contributors
```

The Python package metadata also lists `HookStorm Contributors` as the author. Separately, `docs/ROADMAP.md` identifies `blvxx` as product owner. These repository statements are not, by themselves, a complete chain-of-title audit. **Do not assume that product ownership automatically proves sole copyright ownership of every file or contribution.**

### What the current MIT license allows

Subject to retaining the required copyright and license notices, MIT permits recipients to use, copy, modify, publish, distribute, sublicense, and sell the software. That includes commercial use and commercial forks.

Consequences:

- A third party may make and sell its own version derived from the MIT-licensed Community code.
- The repository owner cannot stop those uses merely by changing the license for a future release.
- Making the repository private does not delete forks or local copies that already exist.
- The official HookStorm brand and name are separate from the copyright license; MIT does not grant a general right to present a fork as the official HookStorm product.

References: [GitHub — Licensing a repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository), [GitHub — Terms of Service, license grant and contributions](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service), and [Choose a License — MIT](https://choosealicense.com/licenses/mit/).

## 2. What must not be changed casually

Until the rights audit in Section 6 is complete:

- do not replace the root `LICENSE`;
- do not change `license = "MIT"` in `pyproject.toml`;
- do not rewrite historical copyright notices;
- do not claim that existing public releases are proprietary;
- do not tell users that commercial use of the existing MIT code is prohibited;
- do not remove or weaken notices required by MIT;
- do not add a restrictive license to already-published source files without a documented decision and qualified review.

A new license can govern newly authored code or future releases only where the relevant rights holders have authority to grant it. It does not erase permissions already granted for copies distributed under MIT.

## 3. Proposed license map

| Component | Proposed status | Rule |
|---|---|---|
| Existing public HookStorm Community code | MIT | Keep current published license and notices |
| Future Community contributions | MIT | Accept under the current repository contribution terms |
| New proprietary Pro service | Proprietary, in a separate private repository | Only for code with verified rights and compatible dependencies |
| New Enterprise service/deployment tooling | Proprietary, in a separate private repository or controlled distribution | Requires ownership review, dependency review, and written customer terms |
| Documentation in this repository | Follow the repository's documented terms and any file-specific notice | Do not silently assume source-code and documentation rights are identical |
| Third-party dependencies and assets | Their respective licenses | Preserve notices and satisfy all conditions |
| HookStorm name, logo, and official identity | Separate brand/trademark policy | Do not assume the MIT license grants trademark rights |

This is a proposed future boundary, not a statement that Pro or Enterprise code already exists.

## 4. Open-core rules

1. **Community remains useful.** Do not intentionally degrade it or move existing MIT features into a paywalled edition.
2. **Commercial add-ons must be distinct.** Paid value should come from separately developed services, additional code, hosted operations, enterprise administration, or support.
3. **MIT obligations remain.** If a proprietary service uses the Community package, retain applicable notices and comply with the MIT license for that package.
4. **No copied code without rights.** Do not copy Community or third-party source into a proprietary repository and assume it becomes proprietary merely because the destination is private.
5. **No license laundering.** A private repository does not change the license of code copied from an MIT or third-party project.
6. **No hidden security downgrade.** Commercial modules must use the same validated core and preserve loopback, SSRF, replay, privacy, and evidence boundaries.
7. **No premature cloud product.** Hosted storage, synchronization, telemetry, and paid infrastructure remain gated by the product roadmap and user-validation plan.

## 5. Contributor policy

### Current position

`CONTRIBUTING.md` currently states that contributions are provided under MIT. This is consistent with the public Community repository.

The repository does not currently describe a dual-licensing or copyright-assignment process. Do not imply that contributors have assigned copyright to the project owner.

### Future Community contributions

Until a new written policy is approved:

- treat pull requests to the public Community repository as MIT contributions under the existing contribution terms;
- preserve contributor attribution and repository history;
- do not promise that a contribution will be relicensed under proprietary terms;
- do not copy community-contributed code into a proprietary edition unless the required rights are separately established.

### If dual licensing is later required

Before accepting contributions intended to be distributed under both MIT and proprietary terms:

1. Obtain qualified legal advice on the contributor agreement and governing law.
2. Decide whether the project needs a Contributor License Agreement (CLA), copyright assignment, or another written grant.
3. Make the agreement explicit about the rights needed, including the ability to distribute and sublicense the contribution under the planned commercial terms.
4. Require contributors to confirm that they have the right to contribute the code and to disclose relevant employer or third-party restrictions.
5. Keep signed agreements and a record linking the agreement to the contributor and contribution.
6. Update `CONTRIBUTING.md` before accepting contributions under the new process.

A CLA does not automatically transfer copyright: the exact grant must be read and approved. Do not use a Developer Certificate of Origin (DCO) as a substitute for broader relicensing rights unless counsel confirms that it grants the rights the project needs.



## Preliminary audit result — 7 December 2026

The initial repository review is documented in [LICENSING_AUDIT.md](LICENSING_AUDIT.md). It reviewed 470 default-branch commit records and 195 pull requests. The visible author metadata shows blvxx and Dependabot, with no external human GitHub author in the records reviewed. No Co-authored-by or Signed-off-by trailers were found in the reviewed commit messages.

This is evidence about repository metadata, **not legal proof of ownership**. The report identifies open items in the desktop bundle (Qt/PySide6 and Inno Setup), a missing dependency lock/SBOM, and the need to verify code and asset provenance outside GitHub history.

The current MIT notice and package author metadata remain unchanged pending confirmation of the legal rights holders. Do not treat this preliminary report as a complete chain-of-title opinion.

## 6. Rights and dependency audit checklist

Complete this before creating or selling a proprietary edition.

### Code ownership and provenance

- [x] Review the visible default-branch commit and pull-request history. See [LICENSING_AUDIT.md](LICENSING_AUDIT.md).
- [x] Check reviewed commit messages for Co-authored-by and Signed-off-by trailers; none were found in the snapshot reviewed.\n- [ ] Identify the legal author/rightsholder for all substantial code, tests, documentation, and assets; GitHub metadata is not sufficient.
- [ ] Review merged and unmerged pull requests for third-party contributions.
- [ ] Confirm whether any employer, client, contractor, or other party may own relevant work.\n- [ ] Review external snippets, examples, copied code, and AI-assisted source provenance.
- [ ] Record written assignments or licenses where needed.
- [ ] Resolve the mismatch between the current `HookStorm Contributors` copyright notice and any future decision to name a specific rights holder. Do not change the notice until supported by evidence.

### Dependencies and assets

- [x] Inventory declared direct dependencies, optional extras, CI tools, and desktop packaging tools. See [LICENSING_AUDIT.md](LICENSING_AUDIT.md).\n- [x] Check upstream license metadata for the declared direct Python dependencies and selected build tools.\n- [ ] Generate a complete resolved direct and transitive dependency inventory for core and optional extras.
- [ ] Review all licenses for runtime, development, MCP, desktop, build, and bundled assets.\n- [ ] Verify the actual Qt/PySide6 modules included in the Windows desktop bundle and choose an LGPL-compliant or commercial distribution path.\n- [ ] Resolve the Inno Setup commercial-use/license position before a paid installer release.
- [ ] Record required notices, attribution, source-distribution, and other conditions.
- [ ] Review copied examples, snippets, templates, icons, fonts, screenshots, and generated assets.
- [ ] Add a machine-readable SBOM and third-party notices to release artifacts.

The current `pyproject.toml` includes runtime dependencies such as HTTPX, HTTPCore, PyYAML, and idna, plus optional pytest, MCP, and PySide6 dependencies. The Windows build also uses PyInstaller and Inno Setup. The preliminary audit records upstream license information checked for these declared components, but no lockfile or SBOM is present; transitive package and exact bundled-binary review remain open.

### Brand and distribution

- [ ] Identify who owns or is authorized to use the HookStorm name, logo, domain, and artwork.
- [ ] Search for conflicting marks in target markets before investing in registration.
- [ ] Define how third-party forks may refer to compatibility without implying official endorsement.
- [ ] Prepare separate commercial terms, privacy terms, support terms, and customer data-processing terms if a hosted or enterprise offer is approved.

## 7. Repository instructions for contributors and AI agents

- Do not change `LICENSE`, `pyproject.toml` license/author metadata, copyright notices, or contribution terms without an explicit, reviewed task.
- Do not assert exclusive ownership of all current repository code based only on the product-owner field.
- Do not add code copied from a third-party repository to a proprietary module without checking its license and provenance.
- Do not treat generated code as automatically free of third-party obligations; review its source, dependencies, and output.
- Keep proprietary service credentials, signing keys, customer data, and private infrastructure configuration out of the public repository.
- Keep public Community behavior and security boundaries intact.
- Record license and provenance decisions in this file and in the relevant pull request.

## 8. Practical recommendation

For now:

1. Keep the public Community repository under MIT.
2. Complete the code ownership and dependency audit before promising exclusive commercial rights.
3. Validate independent use before building a hosted Pro service.
4. Keep future proprietary work in a separate private repository, with a clean dependency boundary to the MIT Community package.
5. Introduce a contributor agreement only if the product actually needs broader relicensing rights for future contributions.

This gives HookStorm a credible open-core path without making promises that the current license, contributor record, or product validation do not support.

## 9. References

- [Current repository LICENSE](../LICENSE)
- [Current contribution policy](../CONTRIBUTING.md)
- [Project roadmap](ROADMAP.md)
- [Commercial strategy](COMMERCIAL_STRATEGY.md)
- [User validation plan](user-validation.md)
- [GitHub — Licensing a repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)
- [GitHub — Terms of Service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)
- [Choose a License — MIT](https://choosealicense.com/licenses/mit/)
- [GitHub Open Source Guide — The Legal Side of Open Source](https://github.com/github/opensource.guide/blob/main/_articles/legal.md)
