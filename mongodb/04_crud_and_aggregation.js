// =====================================================================================
// IT8417 Job Portal - CRUD and aggregation on the MongoDB collections (mongosh)
// Run in mongosh or in the Atlas shell:   use jobportal   then   load("04_crud_and_aggregation.js")
// The CRUD part works on candidate 7 and removes what it adds, so the data stays the same.
// =====================================================================================

// ---------- CREATE: an endorsement (embedded array) and a recruiter note
db.candidate_profiles.updateOne(
  { _id: 7 },
  { $push: { endorsements: { endorsement_id: "DEMO-1", endorser: "Test Recruiter", relation: "recruiter",
                             skill: "Azure", rating: 4, comment: "Demo endorsement", created_at: new Date(),
                             source: "demo" } } });
const note = db.recruiter_notes.insertOne(
  { candidate_id: 7, recruiter: "Test Recruiter", note: "Demo note", tags: ["demo"], created_at: new Date() });

// ---------- READ: the profile with its endorsements, and the newest notes of the candidate
printjson(db.candidate_profiles.findOne({ _id: 7 }, { name: 1, profile_likes: 1, endorsements: 1 }));
db.recruiter_notes.find({ candidate_id: 7 }).sort({ created_at: -1 }).limit(3).forEach(printjson);

// ---------- UPDATE: one more like (atomic counter) and new tags on the note
db.candidate_profiles.updateOne({ _id: 7 }, { $inc: { profile_likes: 1 } });
db.recruiter_notes.updateOne({ _id: note.insertedId }, { $set: { tags: ["demo", "follow-up"] } });

// ---------- DELETE: undo the demo changes
db.candidate_profiles.updateOne({ _id: 7 }, { $pull: { endorsements: { endorsement_id: "DEMO-1" } },
                                              $inc: { profile_likes: -1 } });
db.recruiter_notes.deleteOne({ _id: note.insertedId });

// ---------- AGGREGATION 1: average rating per candidate (at least 2 endorsements)
db.candidate_profiles.aggregate([
  { $unwind: "$endorsements" },
  { $group: { _id: "$_id", name: { $first: "$name" }, endorsements: { $sum: 1 },
              average_rating: { $avg: "$endorsements.rating" }, likes: { $first: "$profile_likes" } } },
  { $match: { endorsements: { $gte: 2 } } },
  { $sort: { average_rating: -1, endorsements: -1, likes: -1 } },
  { $limit: 5 }
]).forEach(printjson);

// ---------- AGGREGATION 2: the most endorsed skills and their average rating
db.candidate_profiles.aggregate([
  { $unwind: "$endorsements" },
  { $group: { _id: "$endorsements.skill", endorsements: { $sum: 1 },
              average_rating: { $avg: "$endorsements.rating" } } },
  { $sort: { endorsements: -1 } },
  { $limit: 5 }
]).forEach(printjson);

// ---------- AGGREGATION 3: profiles with their number of recruiter notes ($lookup)
db.candidate_profiles.aggregate([
  { $lookup: { from: "recruiter_notes", localField: "_id", foreignField: "candidate_id", as: "notes" } },
  { $project: { name: 1, profile_likes: 1, notes: { $size: "$notes" } } },
  { $sort: { notes: -1, profile_likes: -1 } },
  { $limit: 5 }
]).forEach(printjson);
