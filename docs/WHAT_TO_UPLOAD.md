# What to send us: a checklist for clients

We use your own customer data to understand what your customers think, in their own words. Send whichever of these you have. Even one helps, and more sources make the picture more reliable.

**What happens to your files:** they stay in one folder on our computer for your project. Before anything is saved, our software removes customers' names, email addresses, phone numbers, street addresses and postcodes. What is left are the words customers used, plus figures such as ratings, reach or order totals. To write the analysis, those cleaned-up words are sent to our AI provider (Anthropic) for processing. We never post anything, never contact your customers, and never collect data from websites we are not allowed to.

## Instagram

- **What it is:** comments on your posts, your post captions, and your direct messages.
- **How to export:** in the Instagram app, open **Accounts Center → Your information and permissions → Download your information**. Choose your account, pick **Some of your information** and tick **Comments**, **Posts** and **Messages**. Set **Format** to **JSON** (not HTML) and **Date range** to the last 12 months. Instagram emails a link when the download is ready, usually within a day.
- **What to send:** the whole downloaded ZIP file. We use `comments.json` (or `post_comments_1.json`), `posts_1.json`, and the `message_1.json` files inside the `messages` folder.
- **What we do with it:** each comment, caption and message becomes one piece of evidence we can quote. Sender names are not kept.
- **Option instead of a download:** if your account is a Professional (business or creator) account, we can connect directly and read your own posts, the comments on them, and their reach, saves and shares. This reads **only your account**, never anyone else's, and never hashtags. We will send separate setup steps.

## Facebook and Instagram post results (Meta Business Suite)

- **What it is:** how each post performed: reach, reactions, comments and shares.
- **How to export:** in **Meta Business Suite → Insights → Content**, choose the date range, then **Export data**, and pick **CSV**.
- **What to send:** the CSV file.
- **What we do with it:** each post's text is kept alongside its results, so we can see which messages land.

## Amazon reviews

- **What it is:** your product reviews on Amazon.
- **How to export:** in **Seller Central → Reports**, or **Brands → Customer Reviews** if you are brand-registered, download the reviews report as a **CSV**.
- **What to send:** the CSV file.
- **What we do with it:** each review (title, text and star rating) becomes one piece of evidence. Reviewer names are removed.

## Shopify customers and orders

- **What it is:** who buys, where they are, what they buy and how much they spend.
- **How to export:** in Shopify admin, go to **Customers → Export**, choose **All customers** and **CSV for Excel**. For orders, go to **Orders → Export**.
- **What to send:** the two CSV files.
- **What we do with it:** we keep city, country, order totals, products, tags and notes. Names, emails, phone numbers and addresses are removed before anything is stored.

## Customer support tickets (Zendesk or Intercom)

- **What it is:** what customers write to you about: problems, questions, complaints.
- **How to export** (the exact menu depends on your plan): in **Zendesk**, open **Views**, pick a view (for example "All solved tickets, last 90 days"), then **Export as CSV**. In **Intercom**, open **Inbox → Conversations**, filter by date, then **Export conversations**.
- **What to send:** the CSV file.
- **What we do with it:** each ticket's subject and first message becomes one piece of evidence, with its status and any satisfaction rating. Customer names and emails are removed.

## Surveys (Typeform or Google Forms)

- **What it is:** answers your customers gave to survey questions.
- **How to export:** in **Typeform**, open the form, then **Results → Responses → Download → CSV**. In **Google Forms**, open **Responses → Link to Sheets**, then **File → Download → CSV**.
- **What to send:** the CSV file.
- **What we do with it:** each response becomes one piece of evidence, as question-and-answer pairs. Questions asking for an email or name are dropped.

## Anything else

Research reports, sales decks, brand guidelines, interview notes and old campaign results are useful too. Send them as PDF, Word, PowerPoint, Excel, CSV or plain text.

## What we never do

- Post, comment or message on your behalf.
- Contact your customers.
- Collect data from websites we are not permitted to, or read other people's accounts.
- Keep your files anywhere but your project folder, or share them with anyone other than the AI provider that processes the cleaned-up text.
- Store customers' names, emails, phone numbers or addresses.

## For the agency: connecting a client's own Instagram account

Use this only for the client's own **Professional** (business or creator) Instagram account, linked to a Facebook Page. Agora reads that one account: its posts, the comments on them, and, if you ask, each post's reach, saves and shares. It never searches hashtags, never reads other accounts, and never posts or replies.

1. At **developers.facebook.com**, create an app (type **Business**) and add the **Instagram** product.
2. Open **Tools → Graph API Explorer**, choose your app, and generate a user token with the permissions **instagram_basic**, **instagram_manage_comments**, **instagram_manage_insights** and **pages_show_list**. Log in as someone who manages the client's Facebook Page.
3. Swap the short-lived token (valid about an hour) for a long-lived one (about 60 days): in the **Access Token Debugger**, open the token and click **Extend Access Token**.
4. Find the account's Instagram user id: in Graph API Explorer, run `me/accounts?fields=instagram_business_account`. The number under `instagram_business_account` is the id.
5. Put both in the `.env` file in the agora folder:

   ```
   INSTAGRAM_ACCESS_TOKEN=...the long-lived token...
   INSTAGRAM_USER_ID=...the id...
   ```

6. Check with `agora doctor --check-sources` (it should say `connected to @youraccount`), then run `agora ingest instagram -p <project> --mine --insights`.

The token expires after about 60 days; repeat step 3 to renew it. Treat it like a password: it lives only in `.env`, which is never committed to git, and Agora never prints it.
