# GhostCorp Bank Financing — Due Diligence Checklist

**Prepared:** December 21, 2026  
**Use:** Working checklist for an initial bank or small-business lender meeting. The lender's own checklist controls.

## A. Business identity and authority

- [ ] Decide the correct legal structure with an Indiana SBDC advisor and qualified legal/tax professionals.
- [ ] Register the entity through Indiana INBiz if appropriate.
- [ ] Obtain formation certificate/articles and current good-standing evidence.
- [ ] Prepare an operating agreement, bylaws, or equivalent governing document.
- [ ] Document all owners, percentages, managers, and authorized signers.
- [ ] Obtain an EIN from the IRS when eligible and needed.
- [ ] Confirm business address, contact information, licenses, permits, and any lease.
- [ ] Open a business deposit account using the bank's secure onboarding process.
- [ ] Confirm the legal entity, not merely a project name or GitHub account, owns the assets offered.

**Do not send Social Security numbers, bank routing numbers, account numbers, passwords, or identity documents through ordinary chat or email. Use the lender's verified secure portal.**

## B. Financial evidence

- [ ] Business tax returns, if filed.
- [ ] Personal tax returns for owners/guarantors, if required by the lender.
- [ ] Current business bank statements.
- [ ] Current personal financial statement for each required owner/guarantor.
- [ ] Business profit-and-loss statement.
- [ ] Business balance sheet.
- [ ] Cash-flow statement.
- [ ] Schedule of business debts and monthly payments.
- [ ] Accounts receivable and payable aging, if applicable.
- [ ] Startup opening balance sheet if there is no operating history.
- [ ] Monthly forecast for at least 24 months, with documented assumptions.
- [ ] Downside case and break-even analysis.
- [ ] Reconcile every revenue claim to contracts, invoices, payment processor reports, and bank deposits.

If the business has no operating history or revenue, state that plainly and provide startup projections rather than fabricated historical financial statements.

## C. Software/IP title and technical diligence

- [ ] Confirm the legal owner of every material repository and asset.
- [ ] Export repository contributor and commit histories.
- [ ] Obtain signed assignments or licenses from contributors where required.
- [ ] Review employer, contractor, school, and prior-client IP obligations.
- [ ] Review all third-party code and dependency licenses.
- [ ] Generate software bills of materials (SBOMs).
- [ ] Document rights to models, datasets, images, fonts, audio, video, and other media.
- [ ] Identify domains, trademarks, app-store accounts, cloud accounts, and transfer restrictions.
- [ ] Produce immutable source snapshots and commit SHAs.
- [ ] Produce reproducible build instructions and clean build logs.
- [ ] Produce automated test results and a known-defects list.
- [ ] Produce architecture, data-flow, security, privacy, and backup documentation.
- [ ] Demonstrate each claimed feature and label it implemented, partial, planned, blocked, or unverified.
- [ ] Confirm deployment, uptime, hosting cost, and provider dependencies with actual evidence.
- [ ] Obtain independent legal title review and valuation if the lender requires them.

## D. Loan request

- [ ] Identify the exact amount requested.
- [ ] Obtain vendor quotes for each proposed use of funds.
- [ ] Build a line-item use-of-proceeds budget.
- [ ] Tie each expense to a milestone and deliverable.
- [ ] Identify any required borrower injection, matching funds, or fees.
- [ ] Identify the repayment source and document it.
- [ ] List collateral and existing liens accurately.
- [ ] Review personal-guarantee requirements before signing.
- [ ] Ask whether the lender has a startup, microloan, SBA, or community-development product.

## E. Questions to ask the lender

1. Do you lend to pre-revenue software startups in Indiana?
2. What operating history, credit, owner contribution, and cash-flow evidence do you require?
3. Do you accept software intellectual property as collateral? If yes, what valuation and legal-title standards apply?
4. Would you consider a loan based on a defined development budget rather than IP collateral?
5. Is an SBA-backed loan, microloan, or community development lender a better fit?
6. What personal guarantee or personal collateral could be required?
7. What exact application forms, tax records, statements, and projections should be prepared?
8. What fees, interest rates, repayment terms, and timing apply?

## F. Do not sign until reviewed

- [ ] Personal guarantee.
- [ ] Security agreement or IP security agreement.
- [ ] UCC financing statement authorization.
- [ ] Cross-collateralization or blanket lien.
- [ ] Assignment of domain names, source code, trademarks, or customer contracts.
- [ ] Any document that transfers ownership or grants broad rights to a lender.

Have an attorney review any document that pledges or transfers IP. A lien may affect the ability to sell, license, refinance, or transfer the software later.

## G. Current evidence gaps

Based on the preliminary register and current repository README:
- Legal borrower/entity status has not been confirmed.
- Exclusive ownership and contributor assignments have not been established.
- The primary backend describes itself as experimental.
- The backend repository has no declared license.
- Live deployment, connected providers, autonomous operations, and revenue are not verified by repository contents.
- No independent valuation or eligible collateral value has been established.

These are work items, not reasons to misstate the project's status.