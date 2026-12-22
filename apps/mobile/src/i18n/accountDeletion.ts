/**
 * EN/FR strings for account deletion (Google Play requirement).
 * The app has no i18n library yet: the device locale picks the language.
 */
export type Lang = 'en' | 'fr';

export function deviceLang(): Lang {
  try {
    const locale = Intl.DateTimeFormat().resolvedOptions().locale || 'en';
    return locale.toLowerCase().startsWith('fr') ? 'fr' : 'en';
  } catch {
    return 'en';
  }
}

type Keys =
  | 'deleteAccount'
  | 'explain'
  | 'passwordLabel'
  | 'passwordHint'
  | 'confirm'
  | 'cancel'
  | 'wrongPassword'
  | 'passwordRequired'
  | 'genericError'
  | 'deletedNotice';

export type AccountDeletionStrings = Record<Keys, string>;

const STRINGS: Record<Lang, AccountDeletionStrings> = {
  en: {
    deleteAccount: 'Delete account',
    explain:
      'This permanently deletes your account and all its data from the server: readings, meals, photos and logs. This cannot be undone.',
    passwordLabel: 'Password',
    passwordHint: 'Enter your password to confirm',
    confirm: 'Delete forever',
    cancel: 'Cancel',
    wrongPassword: 'Wrong password.',
    passwordRequired: 'Enter your password.',
    genericError: 'Could not delete the account. Try again later.',
    deletedNotice: 'Your account and its data have been deleted.',
  },
  fr: {
    deleteAccount: 'Supprimer le compte',
    explain:
      'Votre compte et toutes ses données seront définitivement effacés du serveur : glycémies, repas, photos et journaux. Impossible de revenir en arrière.',
    passwordLabel: 'Mot de passe',
    passwordHint: 'Saisissez votre mot de passe pour confirmer',
    confirm: 'Supprimer définitivement',
    cancel: 'Annuler',
    wrongPassword: 'Mot de passe incorrect.',
    passwordRequired: 'Saisissez votre mot de passe.',
    genericError: 'Impossible de supprimer le compte. Réessayez plus tard.',
    deletedNotice: 'Votre compte et ses données ont bien été supprimés.',
  },
};

export function accountDeletionStrings(lang: Lang = deviceLang()): AccountDeletionStrings {
  return STRINGS[lang];
}
