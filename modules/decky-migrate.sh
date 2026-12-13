legacy_state=$1
steam_state=$2
steam_user=$3

if [[ -d "$steam_state/homebrew" ]]; then
  exit 0
fi

# Stage under the root-owned state directory. Keep the old generation's
# files available so Decky can still run if the system rolls back.
staging=$(mktemp -d "$legacy_state/.steam-user.XXXXXXXX")
trap 'rm -rf -- "$staging"' EXIT
for directory in homebrew plugins settings; do
  if [[ -d "$legacy_state/$directory" && ! -L "$legacy_state/$directory" ]]; then
    cp -a -- "$legacy_state/$directory" "$staging/"
  fi
done

steam_owner="$steam_user:$(id -gn "$steam_user")"
legacy_uid=$(id -u glacier-decky)
find "$staging" -uid "$legacy_uid" -exec chown -h --from="$legacy_uid" -- "$steam_owner" {} +
install -d -m 0750 -o "$steam_user" -g "$(id -gn "$steam_user")" "$staging/homebrew"
chmod 0755 "$staging"
mv -T -- "$staging" "$steam_state"
trap - EXIT
