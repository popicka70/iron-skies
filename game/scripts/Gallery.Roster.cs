namespace IronSkies.Game;

public sealed partial class Gallery
{
    private sealed record AircraftInfo(string Id, string ShortName, string FullName);

    private static readonly AircraftInfo[] Aircraft =
    {
        new("spitfire-mk2a", "Spitfire Mk IIa", "Supermarine Spitfire Mk IIa"),
        new("spitfire-mk9", "Spitfire LF Mk IX", "Supermarine Spitfire LF Mk IX"),
        new("hurricane-mk2b", "Hurricane Mk IIb", "Hawker Hurricane Mk IIb"),
        new("yak1", "Yak-1", "Yakovlev Yak-1"),
        new("yak9", "Yak-9D", "Yakovlev Yak-9D"),
        new("il2m3", "Il-2M3 Shturmovik", "Ilyushin Il-2M3 Shturmovik"),
        new("bf109-f2", "Bf 109 F-2", "Messerschmitt Bf 109 F-2"),
        new("bf109-g6", "Bf 109 G-6", "Messerschmitt Bf 109 G-6"),
        new("bf109-k4", "Bf 109 K-4", "Messerschmitt Bf 109 K-4"),
        new("ju87d", "Ju 87 D-5", "Junkers Ju 87 D-5 Stuka"),
        new("ju88-a4", "Ju 88 A-4", "Junkers Ju 88 A-4"),
        new("c47", "C-47A Skytrain", "Douglas C-47A Skytrain"),
        new("b26b", "B-26B Marauder", "Martin B-26B Marauder"),
        new("b25j", "B-25J Mitchell", "North American B-25J Mitchell"),
        new("a20g", "A-20G Havoc", "Douglas A-20G-35-DO Havoc"),
        new("b17g", "B-17G Flying Fortress", "Boeing B-17G Flying Fortress"),
        new("b24j", "B-24J Liberator", "Consolidated B-24J-155-CO Liberator"),
        new("lancaster-b1", "Lancaster B.I", "Avro Lancaster B.I"),
        new("halifax-b3", "Halifax B.III", "Handley Page Halifax B.III"),
        new("wellington-bx", "Wellington B Mk X", "Vickers Wellington B Mk X"),
        new("pe2", "Pe-2FT", "Petlyakov Pe-2FT"),
        new("il4", "Il-4 (DB-3F)", "Ilyushin Il-4 (DB-3F)"),
        new("tu2", "Tu-2S", "Tupolev Tu-2S"),
        new("he111-h16", "He 111 H-16", "Heinkel He 111 H-16"),
        new("bf110-g4", "Bf 110 G-4", "Messerschmitt Bf 110 G-4/R6"),
        new("ju52-3m", "Ju 52/3m", "Junkers Ju 52/3m g4e/g7e"),
        new("p51d-25", "P-51D-25 Mustang", "North American P-51D-25 Mustang"),
        new("fw190-a8", "Fw 190 A-8", "Focke-Wulf Fw 190 A-8"),
        new("fw190-d9", "Fw 190 D-9", "Focke-Wulf Fw 190 D-9"),
        new("p47b", "P-47B Thunderbolt", "Republic P-47B Thunderbolt"),
        new("p47d-25", "P-47D-25 Thunderbolt", "Republic P-47D-25-RE Thunderbolt"),
        new("typhoon-1b", "Typhoon Mk Ib", "Hawker Typhoon Mk Ib"),
        new("tempest-v", "Tempest V", "Hawker Tempest V"),
        new("spitfire-mk14", "Spitfire F Mk XIVe", "Supermarine Spitfire F Mk XIVe"),
        new("ar234-b2", "Ar 234 B-2", "Arado Ar 234 B-2 Blitz"),
        new("ho229-v3", "Ho 229 V3", "Horten Ho 229 V3"),
        new("me163-b1a", "Me 163 B-1a", "Messerschmitt Me 163 B-1a Komet"),
        new("me262-a1a", "Me 262 A-1a", "Messerschmitt Me 262 A-1a Schwalbe"),
        new("mosquito-fb6", "Mosquito FB Mk VI", "de Havilland Mosquito FB Mk VI"),
        new("p38j", "P-38J-25", "Lockheed P-38J-25-LO Lightning"),
        new("p39q", "P-39Q-15 Airacobra", "Bell P-39Q-15 Airacobra"),
        new("la5fn", "La-5FN", "Lavochkin La-5FN"),
        new("la7", "La-7", "Lavochkin La-7"),
        new("yak3", "Yak-3", "Yakovlev Yak-3"),
    };
}
