{ pkgs
, python
, engine
, model
, chatTemplate ? null
}:

# The model's tokenizer, exported from the model file at build time: the same files the setup writes into
# its pack folder (vocab.json, merges.txt, token_type.json, tokenizer.json, chat_template.jinja).
#
# The chat template is the model's own when the file has one (the GSQ file does); a checkpoint without one
# (the OBLITERATED one) gets the pinned template (chatTemplate), which is byte for byte the one inside the
# GSQ file.
pkgs.stdenv.mkDerivation {
  pname = "strata-tokenizer";
  version = engine.version;

  nativeBuildInputs = [ python.runtime ];

  dontUnpack = true;
  dontFixup = true;

  buildPhase = ''
    runHook preBuild
    mkdir -p raw converted
    ${engine}/bin/strata-inkling --export-tokenizer ${model} raw
    ${pkgs.lib.optionalString (chatTemplate != null) ''
      if [ ! -f raw/chat_template.jinja ]; then
        cp ${chatTemplate} raw/chat_template.jinja
      fi
    ''}
    test -f raw/chat_template.jinja || { echo "the model has no chat template and no pinned one was given" >&2; exit 1; }
    ${python.runtime}/bin/python3 ${../terminal/tools/inkling_tokenizer.py} \
      --hf-json raw/tokenizer.hf.json --template raw/chat_template.jinja --out converted
    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall
    mkdir -p $out
    cp -r converted/. $out/
    runHook postInstall
  '';

  meta = {
    description = "Strata's tokenizer, exported from the model file";
    platforms = pkgs.lib.platforms.linux;
  };
}
