% SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
% SPDX-License-Identifier: Apache-2.0

function CaptureFisEvidence(folder)
% Capture original ADR-0055 models in a new directory outside the checkout.
arguments
    folder (1,1) string
end
report.fuzzy = ver('fuzzy');
assert(~isempty(report.fuzzy) && usejava('jvm'), 'Require Fuzzy Logic Toolbox and JVM.');
report.matlab = version;
report.release = version('-release');
[status, revision] = system('git rev-parse HEAD');
assert(status == 0, 'Run from the repository root with Git available.');
report.revision = strtrim(revision);
report.sourceSHA256 = Digest([mfilename('fullpath') '.m']);
report.command = sprintf('CaptureFisEvidence("%s")', replace(folder,'"','""'));
destination = java.io.File(char(folder)).getCanonicalFile().toPath();
root = java.io.File(pwd).getCanonicalFile().toPath();
assert(~destination.startsWith(root), 'Output must be outside the checkout.');
[created, message] = mkdir(folder);
assert(created && isempty(message), 'Require a new directory. %s', message);

report.inputOrder = ["x","y"];
report.outputOrder = ["lift","trim"];
points = [0 1; 4 1; 0 0; 4 0; 1 .25; 1.5 0; 2 .5; 3 .75; 2.5 1];
kinds = ["Mamdani","Sugeno0","Sugeno1"];
for k = 1:numel(kinds)
    fis = BuildModel(kinds(k));
    file = fullfile(folder,kinds(k) + ".fis");
    before = Evaluate(fis,points);
    writeFIS(fis,file);
    restored = readfis(file);
    assert(strcmp(class(fis),class(restored)), 'System type changed.');
    for key = ["Name","AndMethod","OrMethod","ImplicationMethod", ...
            "AggregationMethod","DefuzzificationMethod","Inputs","Outputs","Rules"]
        assert(isequaln(fis.(key),restored.(key)), 'Changed field %s in %s.', key, file);
    end
    after = Evaluate(restored,points);
    for j = 1:numel(before)
        % Stack locations in the two warning transcripts may differ.
        assert(isequaln(rmfield(before(j).rows,'transcript'), ...
            rmfield(after(j).rows,'transcript')), 'Round trip changed %s.', file);
    end
    report.models(k).name = kinds(k);
    report.models(k).before = before;
    report.models(k).after = after;
end
writelines(string(jsonencode(report)),fullfile(folder,"report.json"),Encoding="UTF-8");
files = [kinds + ".fis","report.json"];
sums = strings(size(files));
for k = 1:numel(files)
    sums(k) = Digest(fullfile(folder,files(k))) + "  " + files(k);
end
writelines(sums,fullfile(folder,"SHA256SUMS"),Encoding="UTF-8");
end

function fis = BuildModel(kind)
if kind == "Mamdani"
    fis = mamfis(Name=kind,AndMethod="min",OrMethod="max", ...
        ImplicationMethod="min",AggregationMethod="max",DefuzzificationMethod="centroid");
    types = ["trimf","trimf","trapmf","trapmf"];
    params = {[-2 -1 .5],[-.5 1 2],[-1 0 2 5],[3 6 8 9]};
else
    fis = sugfis(Name=kind,AndMethod="prod",OrMethod="probor",DefuzzificationMethod="wtaver");
    if kind == "Sugeno0"
        types = repmat("constant",1,4);
        params = {-1,1,2,6};
    else
        types = repmat("linear",1,4);
        params = {[.25 -.5 -.75],[-.125 .5 1],[.5 1 1],[-.25 -1 7]};
    end
end
fis = addInput(fis,[0 4],Name="x");
fis = addMF(fis,"x","trimf",[0 1 3],Name="left");
fis = addMF(fis,"x","trimf",[1 3 4],Name="right");
fis = addInput(fis,[0 1],Name="y");
fis = addMF(fis,"y","trapmf",[-1 0 .25 .75],Name="low");
fis = addMF(fis,"y","trapmf",[.25 .75 1 2],Name="high");
fis = addOutput(fis,[-2 2],Name="lift");
fis = addOutput(fis,[0 8],Name="trim");
outputs = ["lift","lift","trim","trim"];
names = ["down","up","small","large"];
for m = 1:4
    fis = addMF(fis,outputs(m),types(m),params{m},Name=names(m));
end
fis = addRule(fis,[1 0 1 1 1 1; 2 1 2 2 .5 1; 2 -2 2 1 .75 2]);
end

function runs = Evaluate(fis,points)
[previous,previousID] = lastwarn;
restoreLast = onCleanup(@() lastwarn(previous,previousID));
saved = warning;
restore = onCleanup(@() warning(saved));
warning('on','all');
sizes = 101;
if isa(fis,'mamfis')
    sizes = [101 1001];
end
for j = 1:numel(sizes)
    n = sizes(j);
    opts = evalfisOptions(NumSamplePoints=n,OutOfRangeInputValueMessage="warning", ...
        NoRuleFiredMessage="warning",EmptyOutputFuzzySetMessage="warning");
    runs(j).NumSamplePoints = n;
    runs(j).NoRuleFiredMessage = opts.NoRuleFiredMessage;
    runs(j).EmptyOutputFuzzySetMessage = opts.EmptyOutputFuzzySetMessage;
    runs(j).OutOfRangeInputValueMessage = opts.OutOfRangeInputValueMessage;
    runs(j).grid = []; % Sugeno does not sample the output domain.
    if isa(fis,'mamfis')
        for k = 1:2
            bounds = fis.Outputs(k).Range;
            runs(j).grid(:,k) = linspace(bounds(1),bounds(2),n).';
        end
    end
    for i = 1:size(points,1)
        point = points(i,:);
        lastwarn('','');
        % evalfis returns intermediate values for the last input row only.
        [row.transcript,row.output,row.fuzzifiedIn,row.ruleOut, ...
            row.aggregatedOut,row.ruleFiring] = evalc('evalfis(fis,point,opts)');
        [row.lastWarning,row.lastWarningID] = lastwarn;
        row.input = point;
        assert(numel(row.ruleFiring) == 3 && all(isfinite(row.output)), ...
            'Missing firing trace or invalid output at row %d.', i);
        row.noFire = all(row.ruleFiring == 0);
        row.emptySet = [];
        if isa(fis,'mamfis')
            row.emptySet = all(row.aggregatedOut == 0,1);
        end
        assert(row.noFire == (i <= 2), 'Unexpected support at row %d.', i);
        if row.noFire
            assert(~isempty(row.lastWarning) && isequal(row.output,[0 4]), ...
                'Check no-fire warning and midpoint fallback at row %d.', i);
        end
        runs(j).rows(i) = row;
    end
end
end

function hex = Digest(file)
fid = fopen(file,'rb');
assert(fid >= 0, 'Cannot read %s.', file);
closeFile = onCleanup(@() fclose(fid));
md = java.security.MessageDigest.getInstance('SHA-256');
md.update(fread(fid,Inf,'*int8'));
assert(isempty(ferror(fid)), 'Read failed for %s.', file);
hex = lower(reshape(dec2hex(typecast(md.digest(),'uint8'),2).',1,[]));
end
