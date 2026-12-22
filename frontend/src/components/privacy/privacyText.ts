/** Privacy policy text (public page linked from the Google Play listing). Written natively in each language. */
import type { Locale } from '../../i18n';

export type PrivacySection = { title: string; body?: string[]; list?: string[] };

export type PrivacyText = {
  docTitle: string;
  title: string;
  intro: string[];
  sections: PrivacySection[];
  updated: string;
  langLabel: string;
  backToSignIn: string;
};

const en: PrivacyText = {
  docTitle: 'Privacy policy · Health Companion',
  title: 'Privacy policy',
  intro: [
    'Health Companion is a personal project by Safwen Ladhari, built to follow diabetes day to day.',
    'It is not a medical device. Always check your readings on your sensor and your pump.',
  ],
  sections: [
    {
      title: 'Your account',
      body: [
        'You sign in with an email and a password. Accounts are created by the administrator. A random device identifier links your phone to your account.',
      ],
    },
    {
      title: 'What the app collects',
      list: [
        'Glucose, pump and insulin values, read from CamAPS FX notifications. Only CamAPS notifications are read. All others are ignored and never leave your phone.',
        'Steps, calories, distance, exercise and heart rate from Health Connect or Samsung Health, if you allow it.',
        'What you enter yourself: meals and carbs, meal photos, weight, injuries and pain, stress and mood logs, check-ins, sport.',
        'Your voice, only during a Reb3i voice chat that you start.',
      ],
    },
    {
      title: 'Where it goes',
      body: [
        'Your data is sent over HTTPS to the Health Companion server (healthcompanion.saffist3r.xyz), hosted by the project.',
        'Meal photos are sent to Google Gemini to be analysed. So are Reb3i voice clips, along with a short summary of your health context. Voice is not stored.',
        'Glucose shown on your watch and in Android Auto stays on your devices.',
      ],
    },
    {
      title: 'What the app never does',
      list: ['No ads.', 'No analytics or tracking.', 'No selling of your data.', 'No location.'],
    },
    {
      title: 'Sharing',
      body: [
        'Nothing is shared unless you create a link yourself: a live link so family can follow your glucose, or a care-team link. You can turn links off at any time, and care-team links expire.',
      ],
    },
    {
      title: 'Deleting your data',
      body: [
        'You can delete your account and all its data at any time from the app, under Me > Connection and account > Delete account. This permanently removes your readings, meals, photos and logs from the server.',
        'You can also ask for deletion or for a copy of your data by contacting the developer through the Google Play listing.',
      ],
    },
    {
      title: 'Children',
      body: ['Health Companion is not intended for people under 18.'],
    },
  ],
  updated: 'Last updated 22 December 2026',
  langLabel: 'Language',
  backToSignIn: 'Sign in',
};

const fr: PrivacyText = {
  docTitle: 'Politique de confidentialité · Health Companion',
  title: 'Politique de confidentialité',
  intro: [
    'Health Companion est un projet personnel de Safwen Ladhari, conçu pour suivre le diabète au quotidien.',
    'Ce n’est pas un dispositif médical. Vérifiez toujours vos valeurs sur votre capteur et votre pompe.',
  ],
  sections: [
    {
      title: 'Votre compte',
      body: [
        'Vous vous connectez avec une adresse e-mail et un mot de passe. Les comptes sont créés par l’administrateur. Un identifiant aléatoire relie votre téléphone à votre compte.',
      ],
    },
    {
      title: 'Ce que l’application collecte',
      list: [
        'La glycémie et les données de pompe et d’insuline, lues dans les notifications de CamAPS FX. Seules les notifications CamAPS sont lues. Toutes les autres sont ignorées et ne quittent jamais votre téléphone.',
        'Les pas, calories, distances, séances de sport et la fréquence cardiaque, depuis Health Connect ou Samsung Health, si vous l’autorisez.',
        'Ce que vous saisissez vous-même : repas et glucides, photos de repas, poids, blessures et douleurs, stress et humeur, bilans, sport.',
        'Votre voix, uniquement pendant une conversation vocale avec Reb3i que vous lancez.',
      ],
    },
    {
      title: 'Où vont vos données',
      body: [
        'Vos données sont envoyées en HTTPS au serveur de Health Companion (healthcompanion.saffist3r.xyz), hébergé par le projet.',
        'Les photos de repas sont envoyées à Google Gemini pour être analysées. Les messages vocaux Reb3i aussi, accompagnés d’un court résumé de votre contexte de santé. La voix n’est pas conservée.',
        'La glycémie affichée sur votre montre et dans Android Auto reste sur vos appareils.',
      ],
    },
    {
      title: 'Ce que l’application ne fait jamais',
      list: [
        'Aucune publicité.',
        'Aucune mesure d’audience, aucun pistage.',
        'Aucune vente de vos données.',
        'Aucune localisation.',
      ],
    },
    {
      title: 'Partage',
      body: [
        'Rien n’est partagé tant que vous ne créez pas vous-même un lien : un lien en direct pour que vos proches suivent votre glycémie, ou un lien pour votre équipe soignante. Vous pouvez désactiver ces liens à tout moment, et ceux de l’équipe soignante expirent.',
      ],
    },
    {
      title: 'Supprimer vos données',
      body: [
        'Vous pouvez supprimer votre compte et toutes ses données à tout moment depuis l’application, dans Me > Connection and account > Supprimer le compte. Vos glycémies, repas, photos et journaux sont alors effacés définitivement du serveur.',
        'Vous pouvez aussi demander la suppression ou une copie de vos données en contactant le développeur via la fiche Google Play.',
      ],
    },
    {
      title: 'Mineurs',
      body: ['Health Companion n’est pas destiné aux personnes de moins de 18 ans.'],
    },
  ],
  updated: 'Dernière mise à jour : 22 décembre 2026',
  langLabel: 'Langue',
  backToSignIn: 'Se connecter',
};

export function privacyText(locale: Locale): PrivacyText {
  return locale === 'fr' ? fr : en;
}
