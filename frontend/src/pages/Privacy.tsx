import { Link } from 'react-router-dom';
import './Privacy.css';

// Who runs this copy of FamilyTree: set in frontend/.env (not in git), e.g.
//   VITE_SITE_OPERATOR=Your Name
//   VITE_PRIVACY_CONTACT=you@example.com
const OPERATOR = (import.meta.env.VITE_SITE_OPERATOR as string | undefined)?.trim();
const CONTACT = (import.meta.env.VITE_PRIVACY_CONTACT as string | undefined)?.trim();

// Public page, linked from the sign-in screen and from Google's sign-in settings.
// Keep it true to what the app does: update it whenever the app collects or shares more.
export default function Privacy() {
  return (
    <div className="privacy-page">
      <article className="privacy-card">
        <h1>Privacy Policy</h1>
        <p className="privacy-dates">Effective date: December 21, 2026 · Last updated: December 21, 2026</p>

        <p>
          FamilyTree is a family tree website: you sign in, add your relatives and how they are
          connected, and see your family together. It is a personal, non-commercial project run by
          {OPERATOR || 'the person who runs this site'} ("we", "us") on their own server. This policy explains what data FamilyTree keeps,
          how it is used, and your choices.
        </p>

        <h2>Information we collect</h2>
        <ul>
          <li>
            <strong>Account data.</strong> When you sign in with Google, we receive your name, email
            address and profile picture (the openid, email and profile permissions), and nothing else
            from your Google account. When you sign in with your mobile number, we keep that number;
            the code you are texted is sent and checked by Google's Firebase service. We use this
            only to create your account and sign you in.
          </li>
          <li>
            <strong>Family information you add.</strong> The people you and your relatives add to the
            tree and the details entered for them, such as names, gender, dates and places of birth and
            death, contact details, notes, pictures and links, and how they are related.
          </li>
          <li>
            <strong>What you type in the "Ask or tell" box.</strong> Your questions and changes, and
            the answers, are saved so you can see your own conversation later.
          </li>
          <li>
            <strong>Technical data.</strong> The server keeps basic logs, such as the network address
            a request came from and the page asked for, to run and protect the site. Your browser
            stores a sign-in token so you stay signed in. FamilyTree uses no advertising or tracking
            cookies and no analytics.
          </li>
        </ul>

        <h2>How we use information</h2>
        <p>
          We use your information only to run FamilyTree for you and your family: signing you in,
          showing your tree, letting relatives invite each other, and making the changes you ask for.
          We do not sell your data, use it for advertising, or use it to train AI models.
        </p>

        <h2>Google sign-in</h2>
        <p>
          FamilyTree uses Google only to sign you in. It does not ask for access to your Gmail,
          Calendar, Drive, contacts or any other Google data. FamilyTree's use and transfer of
          information received from Google APIs adheres to the{' '}
          <a href="https://developers.google.com/terms/api-services-user-data-policy" target="_blank" rel="noreferrer">
            Google API Services User Data Policy
          </a>
          , including the Limited Use requirements.
        </p>

        <h2>Who can see your family information</h2>
        <p>
          Your family's tree is shared only with your family: the people who are linked to you in
          it, by any chain of parents, children and marriages, and who have joined because a
          relative invited them. Other people using FamilyTree cannot see your family, and you
          cannot see theirs. If a marriage links two families in the tree, both families can see
          each other. Relatives can add to the tree and correct it. Profiles of people who
          have passed away can be changed only by their close relatives. A picture you keep as your
          own private picture of a person is shown only to you. FamilyTree is not public: nothing
          in it can be seen without signing in, and search engines cannot read it.
        </p>

        <h2>AI</h2>
        <p>
          When you use the "Ask or tell" box, your sentence and the names and relationships from your
          part of the tree that are needed to understand it are sent to an AI model provider, which
          works out the answer or the change. FamilyTree can work with different AI providers, such
          as Anthropic (Claude), OpenAI or Google, either directly or through OpenRouter, a service
          that passes requests on to them; the site's operator chooses which one is used.
          Nothing changes in the tree until you confirm it. We use these services only under terms
          that do not allow them to train AI models on your data. The rest of FamilyTree does not send
          your data to any AI provider.
        </p>

        <h2>Sharing</h2>
        <p>
          We share your data only with: the relatives in your tree, as described above; Google, to
          sign you in and to text sign-in codes (Firebase); the AI model provider for the "Ask or tell"
          box, as described above; and where required by law. We do not sell personal data.
        </p>

        <h2>If someone added you</h2>
        <p>
          Relatives may add you, or family members who are not online, to the tree. Each person can
          change or delete only what they added themselves, so you cannot delete what someone else
          created, and they cannot delete what you created. If you are in the tree, ask a relative
          to invite you so you can manage your own profile, or ask the relative who added a detail to
          correct it. If something about you is wrong or should not be there, contact us at the
          address below.
        </p>

        <h2>Data retention and deletion</h2>
        <p>
          We keep your data while your account is active. You can clear your saved "Ask or tell"
          conversation at any time with "Clear history". To delete your account, write to us at the
          address below and we will delete your account and sign-in details within 30 days, except
          where we must keep something by law. Information your relatives added is theirs and stays
          in the tree; the information you added yourself can be removed with your account if you ask. You can also revoke FamilyTree's
          access to your Google account at{' '}
          <a href="https://myaccount.google.com/permissions" target="_blank" rel="noreferrer">
            myaccount.google.com/permissions
          </a>
          .
        </p>

        <h2>Security</h2>
        <p>
          The site is served only over encrypted connections (HTTPS), sign-in uses signed tokens, and
          access to the server is limited to its operator. No system is perfectly secure, but we work
          to protect your information.
        </p>

        <h2>Children</h2>
        <p>
          Family trees naturally include children, added by their relatives. Children under 13 should
          not create their own account. A parent or guardian can ask us to correct or remove a child's
          details at any time.
        </p>

        <h2>Your rights</h2>
        <p>
          Depending on where you live, you may have rights to see, correct, delete or take a copy of
          your data, or to object to how it is used. Contact us at the address below to use them.
        </p>

        <h2>Changes</h2>
        <p>
          We may update this policy and will change the "Last updated" date above. We will tell you on
          the site about any important change.
        </p>

        <h2>Contact</h2>
        <p>
          {OPERATOR ? `${OPERATOR}, FamilyTree` : 'FamilyTree'}
          <br />
          {CONTACT ? <a href={`mailto:${CONTACT}`}>{CONTACT}</a> : 'Ask the person who invited you to this site.'}
        </p>

        <p className="privacy-back">
          <Link to="/">Back to FamilyTree</Link>
        </p>
      </article>
    </div>
  );
}
