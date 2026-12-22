import { useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useAuth } from '../auth/AuthContext';
import { accountDeletionStrings } from '../i18n/accountDeletion';
import { HUD, withAlpha } from '../ui/hud';

/**
 * Quiet destructive action under "Sign out": a red text link that expands
 * into an inline confirm (explanation + password). No modal dialog.
 */
export default function DeleteAccountSection() {
  const { deleteAccount } = useAuth();
  const s = useMemo(() => accountDeletionStrings(), []);
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    setOpen(false);
    setPassword('');
    setError(null);
  };

  const confirm = async () => {
    if (!password) {
      setError(s.passwordRequired);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await deleteAccount(password, s.deletedNotice);
      // On success the auth state flips and this screen unmounts.
      if (result === 'wrong-password') setError(s.wrongPassword);
      else if (result === 'error') setError(s.genericError);
    } catch {
      setError(s.genericError);
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <Pressable
        onPress={() => setOpen(true)}
        accessibilityRole="button"
        hitSlop={8}
        style={({ pressed }) => [st.link, pressed ? { opacity: 0.6 } : null]}
      >
        <Text style={st.linkText}>{s.deleteAccount}</Text>
      </Pressable>
    );
  }

  return (
    <View style={st.sheet}>
      <Text style={st.title}>{s.deleteAccount}</Text>
      <Text style={st.explain}>{s.explain}</Text>

      <Text style={st.label} nativeID="delete-account-password">
        {s.passwordLabel}
      </Text>
      <TextInput
        style={[st.input, error ? { borderColor: HUD.red } : null]}
        value={password}
        onChangeText={(v) => {
          setPassword(v);
          if (error) setError(null);
        }}
        secureTextEntry
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="password"
        placeholder={s.passwordHint}
        placeholderTextColor={HUD.dim}
        accessibilityLabelledBy="delete-account-password"
        editable={!busy}
        onSubmitEditing={confirm}
        returnKeyType="done"
      />
      {error ? (
        <Text style={st.error} accessibilityRole="alert" accessibilityLiveRegion="polite">
          {error}
        </Text>
      ) : null}

      <View style={st.actions}>
        <Pressable
          onPress={close}
          disabled={busy}
          accessibilityRole="button"
          style={({ pressed }) => [st.btn, st.btnGhost, pressed ? { opacity: 0.7 } : null]}
        >
          <Text style={st.btnGhostText}>{s.cancel}</Text>
        </Pressable>
        <Pressable
          onPress={confirm}
          disabled={busy}
          accessibilityRole="button"
          accessibilityState={{ busy, disabled: busy }}
          style={({ pressed }) => [st.btn, st.btnDanger, pressed ? { opacity: 0.8 } : null]}
        >
          {busy ? (
            <ActivityIndicator color={HUD.red} />
          ) : (
            <Text style={st.btnDangerText}>{s.confirm}</Text>
          )}
        </Pressable>
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  link: { alignSelf: 'center', marginTop: 14, minHeight: 44, justifyContent: 'center', paddingHorizontal: 12 },
  linkText: { color: HUD.red, fontSize: 14, fontWeight: '600' },
  sheet: {
    marginTop: 14,
    padding: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: withAlpha(HUD.red, 0.45),
    backgroundColor: withAlpha(HUD.red, 0.06),
  },
  title: { color: HUD.red, fontSize: 16, fontWeight: '700' },
  explain: { color: HUD.inkSoft, fontSize: 13, lineHeight: 19, marginTop: 6 },
  label: { color: HUD.muted, fontSize: 12, marginTop: 14, marginBottom: 6 },
  input: {
    borderWidth: 1,
    borderColor: HUD.line,
    borderRadius: 10,
    padding: 12,
    color: HUD.ink,
    backgroundColor: HUD.bg,
    fontSize: 15,
  },
  error: { color: HUD.red, fontSize: 13, marginTop: 6 },
  actions: { flexDirection: 'row', gap: 10, marginTop: 14 },
  btn: { flex: 1, minHeight: 44, borderRadius: 12, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 10 },
  btnGhost: { backgroundColor: HUD.lineSoft },
  btnGhostText: { color: HUD.ink, fontWeight: '700' },
  btnDanger: { borderWidth: 1, borderColor: HUD.red, backgroundColor: withAlpha(HUD.red, 0.12) },
  btnDangerText: { color: HUD.red, fontWeight: '700' },
});
